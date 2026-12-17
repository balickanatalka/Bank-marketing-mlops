"""Freeze one selected bundle, then report final-test metrics once without training or promotion."""

import argparse
import hashlib
import io
import json
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from scripts.promotion_state import writer_lock
from src.config import ROOT
from src.data.validation import validate_dataframe
from src.lifecycle_artifacts import sha256, write_new
from src.monitoring_report import canonical_hash
from src.pipeline import chronological_split, classification_metrics
from src.serving_bundle import load_bundle


def state_directory() -> Path:
    """Use one ledger for all models so another output directory cannot reuse the holdout."""
    state = ROOT / "artifacts/final_evaluation"
    if state.resolve() != state:
        raise ValueError("Final-evaluation state cannot traverse symlinks")
    state.mkdir(parents=True, exist_ok=True)
    return state


def freeze(bundle: Path, receipt_sha256: str, partitions: Path, partitions_sha256: str) -> dict:
    """Reserve the recorded final partition for an already selected, verified model.

    Read partition metadata only. Final-test rows and labels are not opened here.
    Replacing the selected model for the same holdout requires an explicit new
    experimental protocol; deleting the ledger is not a supported retry mechanism.
    """
    raw_metadata = partitions.read_bytes()
    if hashlib.sha256(raw_metadata).hexdigest() != partitions_sha256:
        raise ValueError("Partition metadata anchor mismatch")
    prepared = json.loads(raw_metadata)
    _, metadata, receipt = load_bundle(bundle, receipt_sha256)
    if not re.fullmatch(r"[0-9a-f]{64}", metadata["raw_sha256"]):
        raise ValueError("Invalid source dataset identity")
    seal = ROOT / "metadata/final_test_seals" / (metadata["raw_sha256"] + ".json")
    if seal.exists():
        raise ValueError(
            "Final test for this dataset was already consumed; use its recorded report"
        )
    if (
        prepared["raw_sha256"] != metadata["raw_sha256"]
        or prepared["config_sha256"] != metadata["data_config_sha256"]
        or metadata["evaluation_split"] != "validation"
        or metadata["final_test_evaluated"] is not False
        or metadata["replay_evaluated"] is not False
    ):
        raise ValueError("Final evaluation requires matching untouched data and frozen selection")
    raw_rows = metadata["data_manifest"]["rows"]
    if type(raw_rows) is not int or raw_rows <= 0:
        raise ValueError("Invalid source row count")
    expected_parts = chronological_split(
        pd.DataFrame({"row_position": np.arange(raw_rows)}), metadata["split"]
    )
    for name, part in expected_parts.items():
        recorded = prepared["splits"][name]
        if len(part) == 0:
            raise ValueError("Empty final-evaluation partition")
        expected = {
            "rows": len(part),
            "start_inclusive": int(part.index[0]),
            "end_exclusive": int(part.index[-1]) + 1,
        }
        if any(
            type(recorded[key]) is not int or recorded[key] != value
            for key, value in expected.items()
        ):
            raise ValueError("Final partition chronology mismatch")
    partition = prepared["splits"]["final_test"]
    # One final report per raw dataset version, including alternative CSV serialization/splits.
    identity = canonical_hash({"raw_sha256": metadata["raw_sha256"], "role": "final_test"})
    state = state_directory()
    path = state / ("frozen-" + identity + ".json")
    record = {
        "schema_version": 1,
        "status": "FROZEN",
        "created_at": time.time(),
        "holdout_id": identity,
        "bundle": str(bundle.resolve()),
        "receipt_sha256": receipt_sha256,
        "model_version": receipt["model_version"],
        "model_name": receipt["model_name"],
        "source_run_id": metadata["source_run_id"],
        "git_sha": metadata["git_sha"],
        "raw_sha256": metadata["raw_sha256"],
        "partition": partition,
        "partitions_sha256": partitions_sha256,
    }
    with writer_lock(state):
        write_new(path, record)
    return {"status": "FROZEN", "freeze": str(path), "freeze_sha256": sha256(path)}


def evaluate(frozen: Path, expected_sha256: str, final_csv: Path) -> dict:
    """Score the frozen final partition once; interrupted scoring remains consumed."""
    state = state_directory()
    frozen_bytes = frozen.read_bytes()
    if (
        frozen.resolve().parent != state
        or hashlib.sha256(frozen_bytes).hexdigest() != expected_sha256
    ):
        raise ValueError("Frozen release anchor/path mismatch")
    record = json.loads(frozen_bytes)
    if record["schema_version"] != 1 or record["status"] != "FROZEN":
        raise ValueError("A frozen selection is required")
    identity = canonical_hash({"raw_sha256": record["raw_sha256"], "role": "final_test"})
    if record["holdout_id"] != identity or frozen.name != "frozen-" + identity + ".json":
        raise ValueError("Frozen holdout identity mismatch")
    with writer_lock(state):
        result_path = state / ("report-" + record["holdout_id"] + ".json")
        consumed = state / ("consumed-" + record["holdout_id"] + ".json")
        if result_path.exists():
            result = json.loads(result_path.read_text(encoding="utf-8"))
            if result["freeze_sha256"] != expected_sha256:
                raise ValueError("Final report belongs to another frozen selection")
            return {**result, "status": "ALREADY_REPORTED"}
        if consumed.exists():
            raise ValueError(
                "Final test consumed by an incomplete attempt; operator review required"
            )
        if sha256(final_csv) != record["partition"]["sha256"]:
            raise ValueError("Final CSV differs from the frozen partition")
        model, metadata, _ = load_bundle(Path(record["bundle"]), record["receipt_sha256"])
        # Reserve before parsing labels/scoring; a crash must not permit another model trial.
        seal = ROOT / "metadata/final_test_seals" / (record["raw_sha256"] + ".json")
        seal.parent.mkdir(parents=True, exist_ok=True)
        write_new(
            seal,
            {
                "schema_version": 1,
                "status": "CONSUMED",
                "role": "final_test",
                "raw_sha256": record["raw_sha256"],
                "model_name": record["model_name"],
                "model_version": record["model_version"],
                "source_run_id": record["source_run_id"],
                "receipt_sha256": record["receipt_sha256"],
                "freeze_sha256": expected_sha256,
                "started_at": time.time(),
            },
        )
        write_new(consumed, {"freeze_sha256": expected_sha256, "started_at": time.time()})
        try:
            raw = final_csv.read_bytes()
            if hashlib.sha256(raw).hexdigest() != record["partition"]["sha256"]:
                raise ValueError("Final bytes differ from the frozen partition")
            frame = pd.read_csv(io.BytesIO(raw))
            validate_dataframe(frame, expected_rows=record["partition"]["rows"])
            if sha256(final_csv) != record["partition"]["sha256"]:
                raise ValueError("Final partition changed during evaluation")
            y = (frame.y == "yes").astype(int)
            with threadpool_limits(limits=1):
                scores = model.predict_proba(frame[list(metadata["schema"])])[:, 1]
            if not np.isfinite(scores).all() or ((scores < 0) | (scores > 1)).any():
                raise ValueError("Invalid final predictions")
            threshold = metadata["parameters"]["decision_threshold"]
            result = {
                "status": "REPORT_ONLY",
                "freeze_sha256": expected_sha256,
                "model_version": record["model_version"],
                "model_name": record["model_name"],
                "receipt_sha256": record["receipt_sha256"],
                "raw_sha256": record["raw_sha256"],
                "code_git_sha": record["git_sha"],
                "source_run_id": record["source_run_id"],
                "final_csv_sha256": record["partition"]["sha256"],
                "rows": len(frame),
                "metrics": classification_metrics(y, scores >= threshold, scores),
                "dummy_metrics": classification_metrics(y, np.zeros(len(y)), np.zeros(len(y))),
                "selection_permitted": False,
                "promotion_permitted": False,
            }
            write_new(result_path, result)
            return result
        except Exception as error:
            write_new(
                state / ("failure-" + record["holdout_id"] + ".json"),
                {
                    "status": "FAILED_CONSUMED",
                    "error_type": type(error).__name__,
                    "freeze_sha256": expected_sha256,
                },
            )
            raise


def main() -> None:
    """Require explicit freeze and evaluation actions, each with external trust anchors."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    freezing = sub.add_parser("freeze")
    freezing.add_argument("--bundle", type=Path, required=True)
    freezing.add_argument("--receipt-sha256", required=True)
    freezing.add_argument("--partitions", type=Path, required=True)
    freezing.add_argument("--partitions-sha256", required=True)
    scoring = sub.add_parser("evaluate")
    scoring.add_argument("--freeze", type=Path, required=True)
    scoring.add_argument("--freeze-sha256", required=True)
    scoring.add_argument("--final-csv", type=Path, required=True)
    for command in (freezing, scoring):
        command.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        parser.error("Explicit --execute required")
    result = (
        freeze(args.bundle, args.receipt_sha256, args.partitions, args.partitions_sha256)
        if args.action == "freeze"
        else evaluate(args.freeze, args.freeze_sha256, args.final_csv)
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
