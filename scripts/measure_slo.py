"""Measure the real ML API for a full 30-minute window in a separate local Compose project."""

import argparse
import json
import math
import os
import platform
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import numpy as np
import yaml

from scripts.demo_lesson11 import Demo, http, wait_http
from scripts.prepare_lesson10 import write_json
from src.config import ROOT
from src.lifecycle_artifacts import sha256
from src.serving_bundle import load_bundle
from src.serving_contract import PredictResponse, example_request


def assess(observations, seconds, server_p95, *, minimum_seconds=1800):
    """Short or incomplete measurements never qualify as a 30-minute SLO PASS."""
    count = len(observations)
    success = sum(row["success"] is True for row in observations)
    availability = success / count if count else None
    client_p95 = (
        float(np.quantile([r["elapsed_seconds"] for r in observations], 0.95)) if count else None
    )
    complete = seconds >= minimum_seconds and count >= 1500
    eligible = (
        complete
        and availability >= 0.99
        and client_p95 < 0.5
        and type(server_p95) in (int, float)
        and math.isfinite(server_p95)
        and 0 <= server_p95 < 0.5
    )
    return {
        "status": "PASS"
        if eligible
        else "FAIL"
        if complete
        else "INSUFFICIENT_DURATION_OR_SAMPLES",
        "duration_seconds": seconds,
        "requests": count,
        "success": success,
        "failed": count - success,
        "availability": availability,
        "error_budget_requests": math.floor(count * 0.01),
        "client_p95_seconds": client_p95,
        "server_promql_p95_seconds": server_p95,
        "targets": {
            "minimum_seconds": minimum_seconds,
            "minimum_requests": 1500,
            "availability": 0.99,
            "p95_seconds": 0.5,
        },
    }


def prediction(base, receipt):
    started = time.monotonic()
    valid, status = False, 0
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(
        base + "/v1/predict",
        data=json.dumps(example_request()).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with opener.open(request, timeout=5) as response:
            status = response.status
            parsed = PredictResponse.model_validate(json.load(response))
            valid = (
                status == 200
                and parsed.model_version == receipt["model_version"]
                and parsed.model_name == receipt["model_name"]
                and parsed.request_id == response.headers.get("X-Request-ID")
            )
    except urllib.error.HTTPError as error:
        status = error.code
    except (OSError, ValueError):
        pass
    return {"success": valid, "http_status": status, "elapsed_seconds": time.monotonic() - started}


def run(args):
    directory = args.output.resolve()
    base = ROOT / "artifacts/readiness"
    if not directory.is_relative_to(base) or directory == base:
        raise ValueError("Use a new artifacts/readiness directory")
    directory.mkdir(parents=True, exist_ok=False)
    _, _, receipt = load_bundle(args.bundle, args.receipt_sha256)
    shutil.copytree(args.bundle, directory / "bundle")
    load_bundle(directory / "bundle", args.receipt_sha256)
    (directory / "current").mkdir()
    shutil.copytree(ROOT / "configs/prometheus", directory / "configs/prometheus")
    compose = yaml.safe_load((ROOT / "compose.monitoring.yaml").read_text(encoding="utf-8"))
    compose["services"]["api"]["ports"] = [f"127.0.0.1:{args.api_port}:8000"]
    compose["services"]["prometheus"]["ports"] = [f"127.0.0.1:{args.prometheus_port}:9090"]
    (directory / "compose.monitoring.yaml").write_text(
        yaml.safe_dump(compose, sort_keys=False), encoding="utf-8"
    )
    runtime = Demo(
        directory, args.docker_host, args.docker_config, args.api_image, args.prometheus_image
    )
    runtime.project = "bank-slo-" + uuid4().hex[:12]
    runtime.environment.update(
        BANK_MONITORING_BUNDLE=str(directory / "bundle"),
        BANK_MONITORING_REPORT_DIR=str(directory / "current"),
        BANK_MONITORING_RECEIPT_SHA256=args.receipt_sha256,
    )
    for image in (args.api_image, args.prometheus_image):
        runtime.command("image", "inspect", image)
    write_json(
        directory / "session.json",
        {
            "project": runtime.project,
            "api_image": args.api_image,
            "prometheus_image": args.prometheus_image,
            "receipt_sha256": args.receipt_sha256,
            "model_version": receipt["model_version"],
            "profile": {
                "clients": 1,
                "interval_seconds": 1,
                "records_per_request": 1,
                "synthetic_only": True,
            },
            "platform": platform.system(),
            "architecture": platform.machine(),
            "logical_cpus": os.cpu_count(),
            "source_sha256": {
                name: sha256(ROOT / name)
                for name in (
                    "src/serving.py",
                    "src/observability.py",
                    "scripts/measure_slo.py",
                    "src/features/build.py",
                )
            },
            "production": False,
            "security_accepted": False,
        },
    )
    runtime.compose("config", "--quiet")
    runtime.compose("up", "--detach", "--no-build", "--pull", "never")
    api, prom = f"http://127.0.0.1:{args.api_port}", f"http://127.0.0.1:{args.prometheus_port}"
    wait_http(api + "/health/ready")
    wait_http(prom + "/-/ready")
    observations = []
    started = time.monotonic()
    next_request = started
    with (directory / "observations.jsonl").open("x", encoding="utf-8", buffering=1) as log:
        while time.monotonic() - started < args.seconds:
            item = prediction(api, receipt)
            item.update(sequence=len(observations), observed_at=datetime.now(UTC).isoformat())
            observations.append(item)
            log.write(json.dumps(item) + "\n")
            if len(observations) % 30 == 0:
                print(
                    json.dumps(
                        {
                            "phase": "measuring",
                            "seconds": round(time.monotonic() - started, 1),
                            "requests": len(observations),
                            "failed": sum(not r["success"] for r in observations),
                        }
                    ),
                    flush=True,
                )
            next_request += 1
            time.sleep(
                max(
                    0,
                    min(next_request - time.monotonic(), started + args.seconds - time.monotonic()),
                )
            )
    duration = time.monotonic() - started
    window = max(60, math.ceil(args.seconds))
    query = (
        "histogram_quantile(0.95,sum by (le)(increase("
        'bank_http_request_duration_seconds_bucket{route="/v1/predict",method="POST"}'
        f"[{window}s])))"
    )
    status, response, _ = http(prom + "/api/v1/query?" + urllib.parse.urlencode({"query": query}))
    write_json(
        directory / "promql.json", {"query": query, "http_status": status, "response": response}
    )
    results = (
        response["data"]["result"] if status == 200 and response.get("status") == "success" else []
    )
    server_p95 = float(results[0]["value"][1]) if results else None
    result = assess(observations, duration, server_p95)
    result.update(api_url=api, prometheus_url=prom, project=runtime.project)
    write_json(directory / "result.json", result)
    runtime.compose("logs", "--no-color", "api")
    print(json.dumps({**result, "directory": str(directory)}), flush=True)
    if result["status"] != "PASS":
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--receipt-sha256", required=True)
    parser.add_argument("--api-image", required=True)
    parser.add_argument("--prometheus-image", required=True)
    parser.add_argument("--docker-host", required=True)
    parser.add_argument("--docker-config", type=Path)
    parser.add_argument("--api-port", type=int, default=8031)
    parser.add_argument("--prometheus-port", type=int, default=9092)
    parser.add_argument("--seconds", type=int, default=1800)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if (
        not args.execute
        or not 1 <= args.seconds <= 7200
        or any(not 1024 <= p <= 65535 for p in (args.api_port, args.prometheus_port))
    ):
        parser.error("Explicit --execute, valid local ports and 1..7200 seconds required")
    run(args)


if __name__ == "__main__":
    main()
