"""Demonstrate new-data CT events, rejection and activation rollback on fresh synthetic cohorts."""

import argparse
import json
import time
from pathlib import Path

from scripts.watch_lesson12 import process_event, verify_checks
from src.config import ROOT
from src.continuous_training import LifecyclePolicy
from src.lifecycle_artifacts import sha256, write_new
from src.monitoring_report import canonical_hash
from src.serving_contract import API_TO_MODEL, example_request


def synthetic_event(directory, *, case="normal"):
    """Independent source IDs/time ranges; target depends on synthetic historical contact only."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    base = {model: example_request()["records"][0][api] for api, model in API_TO_MODEL.items()}
    epoch = time.time() - 20000

    def row(index):
        contacted = index % 2
        return {
            **base,
            "age": 20 + index % 70,
            "previous": 1 + index % 3 if contacted else 0,
            "pdays": 5 if contacted else 999,
            "row_id": index,
            "event_time": epoch + index,
            "y": contacted,
        }

    groups = {
        "training.json": ("ct_train", [*range(400), *range(600, 1000)]),
        "anchor.json": ("anchor_validation", range(400, 600)),
        "evaluation.json": ("ct_evaluation", range(1000, 1200)),
    }
    for name, (role, indices) in groups.items():
        rows = [row(i) for i in indices]
        if case == "missing_labels" and role == "ct_train":
            rows[0]["y"] = None
        write_new(
            directory / name, {"role": role, "labels_available_at": epoch + 1500, "rows": rows}
        )
    event = {
        "schema_version": 1,
        "trigger": "new_data",
        "bootstrap_records": 400,
        "cohorts": {name: sha256(directory / name) for name in groups},
    }
    path = directory / ("event-" + canonical_hash(event) + ".json")
    write_new(path, event)
    if case == "bad_checksum":
        with (directory / "training.json").open("a") as stream:
            stream.write(" ")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--checks", type=Path, required=True)
    parser.add_argument("--checks-sha256", required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        parser.error("Explicit --execute required")
    output = args.output.resolve()
    if not output.is_relative_to(ROOT / "artifacts/lesson12"):
        raise ValueError("Isolated lesson12 output required")
    output.mkdir(parents=True, exist_ok=False)
    proof = verify_checks(args.checks, args.checks_sha256)
    proof.update(status="PASS", receipt_sha256=args.checks_sha256)
    policy = LifecyclePolicy.load(ROOT / "configs/lifecycle.yaml")
    results = {}
    expected = {
        "normal": "PROMOTED",
        "degraded_candidate": "REJECT",
        "activation_failure": "ROLLED_BACK",
        "missing_labels": "BLOCKED",
        "bad_checksum": "BLOCKED",
    }
    for case, status in expected.items():
        event = synthetic_event(output / "inbox" / case, case=case)
        result = process_event(event, output / "controllers" / case, policy, proof, fault=case)
        results[case] = result
        write_new(output / (case + ".json"), result)
        if result["status"] != status:
            write_new(
                output / "failure.json",
                {"case": case, "expected": status, "actual": result["status"]},
            )
            raise ValueError("Lifecycle demonstration gate failed; preserve this attempt")
        if case == "normal":
            repeated = process_event(event, output / "controllers" / case, policy, proof)
            if repeated["status"] != "ALREADY_PROCESSED" or repeated["training_started"]:
                raise ValueError("Repeated event must not retrain")
        print(json.dumps({"case": case, "status": result["status"]}), flush=True)
    write_new(
        output / "summary.json",
        {
            "status": "PASS",
            "scope": "synthetic_ct_and_staging_simulator",
            "cases": {key: value["status"] for key, value in results.items()},
            "checks_sha256": args.checks_sha256,
            "legacy_registry_changed": False,
            "production_deployed": False,
            "security_accepted": False,
        },
    )
    print(json.dumps({"status": "PASS", "output": str(output)}), flush=True)


if __name__ == "__main__":
    main()
