"""Run targeted lifecycle checks and issue a source-bound, non-skipped verification receipt."""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from scripts.watch_lesson12 import CHECK_SOURCES, runtime_identity
from src.config import ROOT
from src.lifecycle_artifacts import sha256, write_new


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to(ROOT / "artifacts/lesson12"):
        raise ValueError("Use a new isolated lesson12 checks directory")
    output.mkdir(parents=True, exist_ok=False)
    env = {
        **os.environ,
        "MLFLOW_DISABLE_TELEMETRY": "true",
        "MLFLOW_DISABLE_AGENT_HINT": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    hashes = {name: sha256(ROOT / name) for name in CHECK_SOURCES}
    runtime = runtime_identity()
    commands = {
        "ruff": [
            sys.executable,
            "-B",
            "-m",
            "ruff",
            "check",
            *[n for n in CHECK_SOURCES if n.endswith(".py")],
        ],
        "pytest": [
            sys.executable,
            "-B",
            "-m",
            "pytest",
            "tests/test_lifecycle_quality.py",
            "tests/test_lifecycle_execution.py",
            "tests/test_drift_trigger.py",
            "-q",
            "-p",
            "no:cacheprovider",
            "--basetemp",
            str(output / "pytest"),
            "--junitxml",
            str(output / "tests.xml"),
        ],
    }
    exits = {}
    for name, command in commands.items():
        with (output / (name + ".log")).open("xb") as log:
            result = subprocess.run(
                command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=300
            )
        exits[name] = result.returncode
        if result.returncode:
            write_new(output / "failure.json", {"failed": name, "exit_code": result.returncode})
            raise SystemExit(result.returncode)
    if any(sha256(ROOT / name) != expected for name, expected in hashes.items()):
        raise ValueError("Source changed during lifecycle validation")
    if runtime_identity() != runtime:
        raise ValueError("Runtime changed during lifecycle validation")
    receipt = output / "checks.json"
    write_new(
        receipt,
        {
            "created_at": time.time(),
            "pytest_exit": exits["pytest"],
            "ruff_exit": exits["ruff"],
            "junit": "tests.xml",
            "junit_sha256": sha256(output / "tests.xml"),
            "source_sha256": hashes,
            "runtime": runtime,
        },
    )
    print(json.dumps({"status": "PASS", "checks": str(receipt), "checks_sha256": sha256(receipt)}))


if __name__ == "__main__":
    main()
