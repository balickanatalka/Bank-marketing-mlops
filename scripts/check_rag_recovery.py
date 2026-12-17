"""Exercise a local Qdrant outage and restore the index without changing the ML service."""

import argparse
import json
import os
import re
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

from src.rag.api import AskResponse
from src.rag.ingest import ROOT, build_index, load_config
from src.serving_contract import PredictResponse, example_request


def run(args) -> dict:
    """Stop only the explicitly selected RAG Compose project; always attempt restoration."""
    if not args.execute or not re.fullmatch(r"bank-rag-[a-z0-9-]+", args.project):
        raise ValueError("Explicit --execute and a dedicated bank-rag-* project required")
    if not args.docker_host.startswith(("npipe://", "unix://")):
        raise ValueError("Only the local Docker engine is allowed")
    output = args.output.resolve()
    if not output.is_relative_to(ROOT / "artifacts"):
        raise ValueError("Use a new artifacts directory")
    output.mkdir(parents=True, exist_ok=False)
    docker = ["docker", "--host", args.docker_host]
    if args.docker_config:
        docker += ["--config", str(args.docker_config.resolve())]
    compose = [
        *docker,
        "compose",
        "--project-name",
        args.project,
        "--file",
        str(ROOT / "compose.rag.yaml"),
    ]

    def command(*arguments):
        result = subprocess.run(
            [*compose, *arguments],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if result.returncode:
            raise RuntimeError("RAG Compose operation failed")
        return result.stdout.strip()

    config = load_config()
    events = []
    started = time.monotonic()
    with httpx.Client(timeout=180, trust_env=False) as client:

        def rag():
            response = client.post(
                "http://127.0.0.1:8032/api/v1/ask",
                json={"question": "Which delimiter is used in bank-additional-full.csv?"},
            )
            if response.status_code == 200:
                parsed = AskResponse.model_validate(response.json())
                if parsed.abstained or parsed.prompt_version != config["prompt_version"]:
                    raise ValueError("RAG answer unavailable or version mismatch")
            return response.status_code

        def ml():
            response = client.post("http://127.0.0.1:8011/v1/predict", json=example_request())
            response.raise_for_status()
            PredictResponse.model_validate(response.json())
            return response.status_code

        def record(phase, **data):
            events.append({"phase": phase, "at": datetime.now(UTC).isoformat(), **data})
            (output / "events.json").write_text(json.dumps(events, indent=2), encoding="utf-8")

        if not command("ps", "--status", "running", "--quiet", "qdrant"):
            raise ValueError("Dedicated Qdrant project is not running")
        if rag() != 200 or ml() != 200:
            raise ValueError("Both services must work before injecting a fault")
        record("before", rag_http=200, ml_http=200)
        stopped = False
        try:
            stopped = True
            command("stop", "qdrant")
            rag_status, ml_status = rag(), ml()
            record(
                "detected",
                rag_http=rag_status,
                ml_http=ml_status,
                diagnosis="Qdrant unavailable; retrieval must fail closed",
            )
            if rag_status != 503 or ml_status != 200:
                raise ValueError("Dependency isolation failed")
        finally:
            if stopped:
                command("up", "--detach", "--no-build", "--pull", "never", "qdrant")
                for _attempt in range(40):
                    try:
                        if (
                            client.get(config["qdrant_url"] + "/healthz", timeout=2).status_code
                            == 200
                        ):
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.25)
                else:
                    raise TimeoutError("Qdrant did not recover")
                # tmpfs is intentionally empty after stop; rebuild the content-addressed index.
                index = build_index(config)
                record("index_restored", **index)
        if rag() != 200 or ml() != 200:
            raise ValueError("Services did not recover")
        record("recovered", rag_http=200, ml_http=200)
    report = {
        "status": "PASS",
        "project": args.project,
        "events": events,
        "elapsed_seconds": time.monotonic() - started,
        "scope": "local_rag_dependency",
    }
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--docker-config", type=Path)
    parser.add_argument(
        "--docker-host",
        default=(
            "npipe:////./pipe/dockerDesktopLinuxEngine"
            if os.name == "nt"
            else "unix:///var/run/docker.sock"
        ),
    )
    parser.add_argument("--execute", action="store_true")
    print(json.dumps(run(parser.parse_args()), indent=2))
