"""Evaluate one operator-supplied monitoring window and save a new aggregate evidence directory."""

import argparse
import json
from pathlib import Path
from uuid import uuid4

from scripts.promotion_state import atomic_json
from src.config import ROOT
from src.monitoring_report import MonitoringPolicy, evaluate_window, markdown_report


def read_bounded(path):
    with path.open("rb") as stream:
        value = stream.read(8 * 1024 * 1024 + 1)
    if len(value) > 8 * 1024 * 1024:
        raise ValueError("Monitoring input exceeds 8 MiB")
    return json.loads(value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--window", required=True, type=Path)
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--policy", type=Path, default=ROOT / "configs/monitoring.yaml")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    base = ROOT / "artifacts/lesson11"
    output = (args.output or base / ("report-" + uuid4().hex)).resolve()
    if base.resolve() != base or output == base or not output.is_relative_to(base):
        raise ValueError("Use a new report directory within artifacts/lesson11")
    report = evaluate_window(
        read_bounded(args.window),
        read_bounded(args.reference),
        MonitoringPolicy.load(args.policy),
        previous=read_bounded(args.previous) if args.previous else None,
    )
    output.mkdir(parents=True, exist_ok=False)
    atomic_json(output / "report.json", report)
    (output / "report.md").write_text(markdown_report(report), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": "PASS",
                "report": str(output / "report.json"),
                "quality_status": report["quality_status"],
            }
        )
    )


if __name__ == "__main__":
    main()
