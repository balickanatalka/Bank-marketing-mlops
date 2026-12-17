"""Run an isolated synthetic monitoring demo with immutable local images and real PromQL."""

import argparse
import copy
import json
import os
import platform
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from uuid import uuid4

from scripts.ci_smoke import synthetic_fixture
from scripts.prepare_lesson10 import file_sha256, prepare, read_json, verify, write_json
from scripts.promotion_state import atomic_json
from src.config import ROOT
from src.monitoring_report import MonitoringPolicy, evaluate_window, markdown_report
from src.serving_contract import API_TO_MODEL, PredictResponse


def http(url, body=None):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
    )
    started = time.monotonic()
    try:
        response = opener.open(request, timeout=5)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        content = response.read()
        value = (
            json.loads(content)
            if response.headers.get_content_type() == "application/json"
            else content.decode("utf-8")
        )
        return response.status, value, time.monotonic() - started


def wait_http(url):
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            if http(url)[0] == 200:
                return
        except (OSError, ValueError):
            pass
        time.sleep(0.25)
    raise TimeoutError("Demo service did not become ready")


class Demo:
    """Only this new Compose project is changed; never operate on historical services."""

    def __init__(self, directory, docker_host, docker_config, api_image, prometheus_image):
        if not docker_host.startswith(("npipe://", "unix://")):
            raise ValueError("Only the local Docker engine is allowed")
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", api_image):
            raise ValueError("Pin the local API image ID")
        if not re.fullmatch(r"prom/prometheus@sha256:[0-9a-f]{64}", prometheus_image):
            raise ValueError("Pin an official Prometheus image digest")
        self.directory, self.sequence = directory, 0
        self.project = "bank-lesson11-" + uuid4().hex[:12]
        self.docker = ["docker", "--host", docker_host]
        if docker_config:
            self.docker += ["--config", str(docker_config.resolve())]
        self.environment = {
            **os.environ,
            "BANK_MONITORING_API_IMAGE": api_image,
            "BANK_MONITORING_PROMETHEUS_IMAGE": prometheus_image,
        }

    def command(self, *args):
        result = subprocess.run(
            [*self.docker, *args],
            cwd=ROOT,
            env=self.environment,
            capture_output=True,
            text=True,
            timeout=120,
        )
        self.sequence += 1
        prefix = self.directory / f"command-{self.sequence:03d}"
        write_json(prefix.with_suffix(".json"), {"arguments": args, "exit_code": result.returncode})
        prefix.with_suffix(".stdout.log").write_text(result.stdout, encoding="utf-8")
        prefix.with_suffix(".stderr.log").write_text(result.stderr, encoding="utf-8")
        if result.returncode:
            raise RuntimeError(f"Docker command failed: {prefix.name}")
        return result.stdout

    def compose(self, *args):
        return self.command(
            "compose",
            "--project-name",
            self.project,
            "--file",
            str(self.directory / "compose.monitoring.yaml"),
            *args,
        )


def run(args):
    base = ROOT / "artifacts/lesson11"
    directory = args.output.resolve()
    if base.resolve() != base or directory == base or not directory.is_relative_to(base):
        raise ValueError("Choose a new directory within artifacts/lesson11")
    directory.mkdir(parents=True, exist_ok=False)
    demo = Demo(
        directory, args.docker_host, args.docker_config, args.api_image, args.prometheus_image
    )
    shutil.copyfile(ROOT / "compose.monitoring.yaml", directory / "compose.monitoring.yaml")
    shutil.copytree(ROOT / "configs/prometheus", directory / "configs/prometheus")
    for image in (args.api_image, args.prometheus_image):
        demo.command(
            "image", "inspect", image
        )  # Fail on missing local images; never build/pull here.
    if args.stage1_evidence:
        verify(args.stage1_evidence.resolve(), args.stage1_sha256)
        prepared = {
            "evidence": args.stage1_evidence.resolve().relative_to(ROOT).as_posix(),
            "evidence_sha256": args.stage1_sha256,
        }
    else:
        prepared = prepare(ROOT / "artifacts/lesson10" / ("lesson11-source-" + uuid4().hex))
    evidence_path = ROOT / prepared["evidence"]
    source = read_json(evidence_path)["models"]["blue"]
    source_bundle = evidence_path.parent / "workspace" / source["bundle"]
    bundle = directory / "bundle"
    shutil.copytree(source_bundle, bundle)
    report_dir = directory / "current"
    report_dir.mkdir()
    demo.environment.update(
        BANK_MONITORING_BUNDLE=str(bundle),
        BANK_MONITORING_REPORT_DIR=str(report_dir),
        BANK_MONITORING_RECEIPT_SHA256=source["receipt_sha256"],
    )
    sources = (
        "src/serving.py",
        "src/observability.py",
        "src/monitoring_report.py",
        "scripts/demo_lesson11.py",
        "scripts/prepare_lesson10.py",
        "configs/monitoring.yaml",
        "pyproject.toml",
        "uv.lock",
        "Dockerfile",
        "compose.monitoring.yaml",
        "configs/prometheus/prometheus.yaml",
        "configs/prometheus/rules.yaml",
        "configs/prometheus/rules.test.yaml",
    )
    for name in sources:
        target = directory / "source" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    write_json(
        directory / "session.json",
        {
            "project": demo.project,
            "api_image": args.api_image,
            "prometheus_image": args.prometheus_image,
            "source_evidence": evidence_path.relative_to(ROOT).as_posix(),
            "source_evidence_sha256": prepared["evidence_sha256"],
            "source_sha256": {name: file_sha256(directory / "source" / name) for name in sources},
            "synthetic_only": True,
            "security_accepted": False,
            "platform": platform.system(),
            "architecture": platform.machine(),
            "logical_cpus": os.cpu_count(),
            "clients": 1,
        },
    )
    # Validate production-duration alert rules on Prometheus' own evaluator, without network.
    mount = f"type=bind,source={directory / 'configs/prometheus'},target=/etc/prometheus,readonly"
    for operation in (("check", "config", "prometheus.yaml"), ("test", "rules", "rules.test.yaml")):
        demo.command(
            "run",
            "--rm",
            "--pull",
            "never",
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges:true",
            "--user",
            "65534:65534",
            "--tmpfs",
            "/tmp:size=128m,mode=1777",
            "--mount",
            mount,
            "--workdir",
            "/etc/prometheus",
            "--entrypoint",
            "/bin/promtool",
            args.prometheus_image,
            *operation,
        )
    demo.compose("config", "--quiet")
    demo.compose("up", "--detach", "--no-build", "--pull", "never")
    api, prom = "http://127.0.0.1:8011", "http://127.0.0.1:9091"
    wait_http(api + "/health/ready")
    wait_http(prom + "/-/ready")
    frame = synthetic_fixture().iloc[:100]  # Synthetic training reference; no holdouts are read.
    records = [
        {api_name: row[feature] for api_name, feature in API_TO_MODEL.items()}
        for row in frame.to_dict("records")
    ]
    reference = {"source_role": "synthetic_train", "records": records}
    policy = MonitoringPolicy.load(ROOT / "configs/monitoring.yaml")
    previous = None
    counts = {"success": 0, "server_error": 0}
    started = time.monotonic()
    for _ in range(60):
        status, _, _ = http(api + "/v1/predict", {"records": records[:1]})
        if status != 200:
            raise ValueError("Healthy baseline request failed")
        counts["success"] += 1
    anchor = time.time() - 180
    for index in range(3):
        current = copy.deepcopy(records)
        if index:
            for row in current:
                for key in (
                    "job",
                    "marital_status",
                    "education",
                    "credit_default",
                    "housing_loan",
                    "personal_loan",
                ):
                    row[key] = "unknown"
        status, response, _ = http(api + "/v1/predict", {"records": current})
        if status != 200:
            raise ValueError("Window inference failed")
        counts["success"] += 1
        parsed = PredictResponse.model_validate(response)
        end = anchor + 60 * index
        window = {
            "window_id": f"synthetic-{index}",
            "model_name": parsed.model_name,
            "model_version": parsed.model_version,
            "start_time": end - 60,
            "end_time": end,
            "decision_threshold": parsed.decision_threshold,
            "records": current,
            "probabilities": [p.probability_yes for p in parsed.predictions],
            "labels": [int(r["age_years"] >= 60) for r in current] if index == 2 else None,
        }
        previous = evaluate_window(window, reference, policy, previous=previous)
        write_json(directory / f"window-{index}.json", previous)
        (directory / f"window-{index}.md").write_text(markdown_report(previous), encoding="utf-8")
        atomic_json(report_dir / "report.json", previous)
    # Let multiple scrapes observe both the target and the histogram counters.
    for _ in range(12):
        status, _, _ = http(api + "/v1/predict", {"records": records[:1]})
        if status != 200:
            raise ValueError("Live prediction failed")
        counts["success"] += 1
        time.sleep(1)
    queries = {
        "target_up": 'up{job="bank-api"}',
        "p95": (
            "histogram_quantile(0.95,sum by (le)(rate("
            'bank_http_request_duration_seconds_bucket{route="/v1/predict",'
            'method="POST"}[5m])))'
        ),
        "p99": (
            "histogram_quantile(0.99,sum by (le)(rate("
            'bank_http_request_duration_seconds_bucket{route="/v1/predict",'
            'method="POST"}[5m])))'
        ),
        "drift_alert": 'ALERTS{alertname="BankDataDrift",alertstate="firing"}',
    }
    for name, query in queries.items():
        status, response, _ = http(
            prom + "/api/v1/query?" + urllib.parse.urlencode({"query": query})
        )
        if status != 200 or response["status"] != "success" or not response["data"]["result"]:
            raise ValueError(f"Missing real PromQL evidence: {name}")
        result = float(response["data"]["result"][0]["value"][1])
        if not 0 <= result < float("inf") or name in {"target_up", "drift_alert"} and result != 1:
            raise ValueError(f"Invalid real PromQL evidence: {name}")
        write_json(directory / ("promql-" + name + ".json"), {"query": query, "response": response})
    if args.failure_seconds:
        print("phase=failure_injection", flush=True)
        demo.compose("logs", "--no-color", "api")
        demo.environment["BANK_MONITORING_RECEIPT_SHA256"] = "0" * 64
        demo.compose("up", "--detach", "--no-build", "--pull", "never", "--force-recreate", "api")
        wait_http(api + "/health/live")
        failed_at = time.monotonic()
        alert = None
        while time.monotonic() - failed_at < args.failure_seconds:
            status, _, _ = http(api + "/v1/predict", {"records": records[:1]})
            if status != 503:
                raise ValueError("Fault injection must return 503")
            counts["server_error"] += 1
            if counts["server_error"] % 10 == 0:
                _, response, _ = http(prom + "/api/v1/alerts")
                alert = next(
                    (
                        a
                        for a in response["data"]["alerts"]
                        if a["labels"]["alertname"] == "BankPredictionErrors"
                        and a["state"] == "firing"
                    ),
                    None,
                )
                print(
                    f"phase=failures count={counts['server_error']} "
                    f"elapsed={time.monotonic() - failed_at:.1f}",
                    flush=True,
                )
                if alert:
                    break
            time.sleep(1)
        write_json(
            directory / "live-error-alert.json",
            {
                "alert": alert,
                "failure_seconds": time.monotonic() - failed_at,
                "counts": counts.copy(),
            },
        )
        demo.compose("logs", "--no-color", "api")
        demo.environment["BANK_MONITORING_RECEIPT_SHA256"] = source["receipt_sha256"]
        demo.compose("up", "--detach", "--no-build", "--pull", "never", "--force-recreate", "api")
        wait_http(api + "/health/ready")
        if not alert:
            raise ValueError("Full-duration live error alert did not fire; evidence preserved")
        status, response, _ = http(api + "/v1/predict", {"records": records[:1]})
        if status != 200 or PredictResponse.model_validate(response).model_version != "1":
            raise ValueError("Recovery prediction failed")
        counts["success"] += 1
    for service in ("api", "prometheus"):
        demo.compose("logs", "--no-color", service)
    summary = {
        "status": "PASS",
        "scope": "synthetic_monitoring_only",
        "project": demo.project,
        "counts": counts,
        "duration_seconds": time.monotonic() - started,
        "availability": counts["success"] / sum(counts.values()),
        "slo_30_minutes": "NOT_ASSESSED",
        "security_accepted": False,
        "api_url": api,
        "prometheus_url": prom,
    }
    write_json(directory / "result.json", summary)
    print(json.dumps({**summary, "directory": str(directory)}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-image", required=True)
    parser.add_argument("--prometheus-image", required=True)
    parser.add_argument("--docker-host", required=True)
    parser.add_argument("--docker-config", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--failure-seconds", type=int, default=0)
    parser.add_argument("--stage1-evidence", type=Path)
    parser.add_argument("--stage1-sha256")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute or not 0 <= args.failure_seconds <= 600:
        parser.error("Explicit --execute and 0..600 failure seconds required")
    if bool(args.stage1_evidence) != bool(args.stage1_sha256):
        parser.error("Existing stage-1 evidence requires its independently retained SHA-256")
    run(args)


if __name__ == "__main__":
    main()
