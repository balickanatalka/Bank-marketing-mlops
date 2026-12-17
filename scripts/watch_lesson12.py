"""Consume immutable new-data events; retraining never uses replay or final_test."""

import argparse
import json
import platform
import re
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from importlib.metadata import version
from pathlib import Path

from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from threadpoolctl import threadpool_limits

from scripts.lifecycle_registry import LifecycleRegistry
from scripts.lifecycle_staging import Staging
from scripts.promotion_state import atomic_json, writer_lock
from src.config import ROOT
from src.continuous_training import LifecyclePolicy, metrics, validate_training_event
from src.features.build import build_preprocessor
from src.lifecycle_artifacts import load_model, sha256, write_new
from src.monitoring_report import canonical_hash
from src.serving_contract import API_TO_MODEL

CHECK_SOURCES = (
    "src/quality_estimation.py",
    "src/continuous_training.py",
    "src/lifecycle_artifacts.py",
    "src/lifecycle_serving.py",
    "src/serving.py",
    "src/serving_contract.py",
    "src/observability.py",
    "src/features/build.py",
    "scripts/lifecycle_registry.py",
    "scripts/lifecycle_staging.py",
    "scripts/watch_lesson12.py",
    "scripts/replay_lesson12.py",
    "scripts/demo_lesson12.py",
    "scripts/check_lesson12.py",
    "scripts/trigger_drift_ct.py",
    "src/monitoring_report.py",
    "configs/monitoring.yaml",
    "configs/lifecycle.yaml",
    "tests/test_lifecycle_quality.py",
    "tests/test_lifecycle_execution.py",
    "tests/test_drift_trigger.py",
)
CHECK_SOURCES = tuple(
    sorted(
        set(CHECK_SOURCES)
        | {path.relative_to(ROOT).as_posix() for path in (ROOT / "src").rglob("*.py")}
        | {
            "scripts/promotion_data.py",
            "scripts/promotion_state.py",
            "uv.lock",
            "pyproject.toml",
            ".python-version",
        }
    )
)


def runtime_identity():
    """Bind qualification to the actual interpreter and critical installed distributions."""
    return {
        "python": platform.python_version(),
        "packages": {
            name: version(name)
            for name in (
                "numpy",
                "pandas",
                "scikit-learn",
                "mlflow",
                "skops",
                "fastapi",
                "pydantic",
                "filelock",
            )
        },
    }


def load_json(path, limit=8 * 1024 * 1024):
    with Path(path).open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Oversized lifecycle document")
    return json.loads(data)


def verify_checks(path, expected_sha256):
    """Bind fresh non-skipped tests to exact reviewed source bytes, not a caller's PASS flag."""
    if sha256(path) != expected_sha256:
        raise ValueError("Verification receipt anchor mismatch")
    proof = load_json(path)
    if proof.get("runtime") != runtime_identity():
        raise ValueError("Lifecycle runtime changed since qualification")
    if (
        proof["pytest_exit"] != 0
        or proof["ruff_exit"] != 0
        or not 0 <= time.time() - proof["created_at"] <= 86400
    ):
        raise ValueError("Missing, failed or stale lifecycle checks")
    junit = (Path(path).parent / proof["junit"]).resolve()
    if (
        not junit.is_relative_to(Path(path).parent.resolve())
        or sha256(junit) != proof["junit_sha256"]
    ):
        raise ValueError("Verification JUnit integrity mismatch")
    cases = ET.parse(junit).getroot().findall(".//testcase")
    if len(cases) < 10 or any(
        c.find("failure") is not None
        or c.find("error") is not None
        or c.find("skipped") is not None
        for c in cases
    ):
        raise ValueError("Executed lifecycle tests required; skip is not PASS")
    if set(proof["source_sha256"]) != set(CHECK_SOURCES):
        raise ValueError("Incomplete lifecycle source coverage")
    modules = {case.get("classname", "").split(".")[-1] for case in cases}
    if not {"test_lifecycle_quality", "test_lifecycle_execution", "test_drift_trigger"} <= modules:
        raise ValueError("Lifecycle quality, execution and drift-trigger tests must run")
    for name, digest in proof["source_sha256"].items():
        target = (ROOT / name).resolve()
        if not target.is_relative_to(ROOT) or sha256(target) != digest:
            raise ValueError("Lifecycle code/configuration changed since tests")
    return proof


def process_event(event_path, output, policy, verification, *, fault=None):
    """The fit operation is unreachable until schema, labels, hashes and chronology pass."""
    output = Path(output).resolve()
    if not output.is_relative_to(ROOT / "artifacts/lesson12"):
        raise ValueError("CT output must be isolated under artifacts/lesson12")
    output.mkdir(parents=True, exist_ok=True)
    with writer_lock(output):
        event_path = Path(event_path).resolve()
        event = load_json(event_path)
        event_hash = canonical_hash(event)
        if event_path.name != "event-" + event_hash + ".json":
            raise ValueError("New-data event anchor mismatch")
        result_path = output / ("decision-" + event_hash + ".json")
        if result_path.exists():
            return {"status": "ALREADY_PROCESSED", "training_started": False}
        cycle = output / ("cycle-" + event_hash[:16])
        try:
            if event["schema_version"] != 1 or event["trigger"] != "new_data":
                raise ValueError("Only explicit new-data events are configured")
            cohorts = {}
            if set(event["cohorts"]) != {"training.json", "evaluation.json", "anchor.json"}:
                raise ValueError("Invalid cohort allowlist")
            for name, digest in event["cohorts"].items():
                source = event_path.parent / name
                if (
                    source.is_symlink()
                    or source.resolve().parent != event_path.parent
                    or sha256(source) != digest
                ):
                    raise ValueError("Cohort checksum/path mismatch")
                cohorts[name] = load_json(source)
            train, evaluation, anchor = validate_training_event(
                cohorts["training.json"],
                cohorts["evaluation.json"],
                cohorts["anchor.json"],
                policy,
                now=time.time(),
            )
            bootstrap_count = event["bootstrap_records"]
            if type(
                bootstrap_count
            ) is not int or not policy.minimum_training_records <= bootstrap_count < len(train[0]):
                raise ValueError("Invalid earlier bootstrap partition")
            if verification.get("status") != "PASS":
                raise ValueError("Executed lifecycle checks required")
            active_path = output / "active.json"
            active = load_json(active_path) if active_path.exists() else None
            previous_model = None
            previous_metadata = None
            if active:
                previous_model, previous_metadata, _ = load_model(
                    active["directory"], active["receipt_sha256"]
                )
                if (
                    previous_metadata["anchor_sha256"] != event["cohorts"]["anchor.json"]
                    or previous_metadata["policy"] != policy.document()
                ):
                    raise ValueError("Active champion anchor/policy mismatch")
            # A consumed cohort pair cannot silently be retried under a different event ID.
            consumed = output / "consumed.json"
            pairs = load_json(consumed) if consumed.exists() else []
            key = canonical_hash(event["cohorts"])
            if key in pairs:
                return {"status": "BLOCKED_INCOMPLETE", "training_started": False}
            evaluation_key = "evaluation:" + event["cohorts"]["evaluation.json"]
            if evaluation_key in pairs:
                result = {"status": "BLOCKED_REUSED_EVALUATION", "training_started": False}
                write_new(result_path, result)
                return result
            atomic_json(consumed, [*pairs, key, evaluation_key])
        except (ValueError, KeyError, TypeError, OSError):
            result = {
                "status": "BLOCKED",
                "training_started": False,
                "reason": "invalid_event_or_missing_evidence",
            }
            write_new(result_path, result)
            return result
        cycle.mkdir()
        # Preserve retrievable code/config/data, not only hashes of a dirty checkout.
        for name, digest in verification["source_sha256"].items():
            target = cycle / "source" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
            if sha256(target) != digest:
                raise ValueError("Lifecycle source changed after verification")
        for name, digest in event["cohorts"].items():
            target = cycle / "data" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(event_path.parent / name, target)
            if sha256(target) != digest:
                raise ValueError("Lifecycle cohort changed after verification")
        write_new(
            cycle / "context.json",
            {
                "event": event,
                "policy": policy.document(),
                "source_sha256": verification["source_sha256"],
                "verification_sha256": verification["receipt_sha256"],
            },
        )
        x_train, y_train = train
        x_new, y_new = evaluation
        x_anchor, y_anchor = anchor
        # Bootstrap uses only the first, earlier training cohort, never anchor or new evaluation.
        champion = Pipeline(
            [
                ("preprocessing", build_preprocessor(list(API_TO_MODEL.values()))),
                ("model", LogisticRegression(C=1.0, max_iter=1000, random_state=policy.seed)),
            ]
        )
        classifier = (
            DummyClassifier(strategy="most_frequent")
            if fault == "degraded_candidate"
            else LogisticRegression(C=policy.challenger_c, max_iter=1000, random_state=policy.seed)
        )
        challenger = Pipeline(
            [
                ("preprocessing", build_preprocessor(list(API_TO_MODEL.values()))),
                ("model", classifier),
            ]
        )
        with threadpool_limits(limits=1):
            if previous_model is not None:
                champion = previous_model
            else:
                champion.fit(x_train.iloc[:bootstrap_count], y_train.iloc[:bootstrap_count])
            challenger.fit(x_train, y_train)
            current = {
                name: metrics(y_new, model.predict_proba(x_new)[:, 1])
                for name, model in (("champion", champion), ("challenger", challenger))
            }
            original = {
                name: metrics(y_anchor, model.predict_proba(x_anchor)[:, 1])
                for name, model in (("champion", champion), ("challenger", challenger))
            }
        store = LifecycleRegistry(cycle / "registry")
        origin = {
            "git_sha": subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
            ).strip(),
            "working_tree_dirty": bool(
                subprocess.check_output(
                    ["git", "--no-optional-locks", "status", "--porcelain"],
                    cwd=ROOT,
                )
            ),
            "scope": "synthetic_ct_only",
            "event_sha256": event_hash,
            "training_sha256": event["cohorts"]["training.json"],
            "evaluation_sha256": event["cohorts"]["evaluation.json"],
            "anchor_sha256": event["cohorts"]["anchor.json"],
            "evaluation_role": "ct_evaluation",
            "policy": policy.document(),
            "seed": policy.seed,
            "source_sha256": verification["source_sha256"],
            "verification_sha256": verification["receipt_sha256"],
            "uv_lock_sha256": sha256(ROOT / "uv.lock"),
            "cycle_context_sha256": sha256(cycle / "context.json"),
        }
        for name, model in (("champion", champion), ("challenger", challenger)):
            measure = {
                **{"current_" + k: v for k, v in current[name].items()},
                **{"anchor_" + k: v for k, v in original[name].items()},
            }
            measure.update(
                current_dummy_ap=float(y_new.mean()), anchor_dummy_ap=float(y_anchor.mean())
            )
            training_rows = cohorts["training.json"]["rows"]
            selected = training_rows[:bootstrap_count] if name == "champion" else training_rows
            training_sha = (
                previous_metadata["training_sha256"]
                if name == "champion" and previous_metadata
                else canonical_hash(selected)
            )
            training_count = (
                previous_metadata["training_records"]
                if name == "champion" and previous_metadata
                else len(selected)
            )
            store.register(
                model,
                {
                    **origin,
                    "candidate": name,
                    "training_records": training_count,
                    "training_sha256": training_sha,
                    "training_fingerprint": "canonical_selected_rows",
                    "training_manifest_sha256": event["cohorts"]["training.json"],
                    "parent_receipt_sha256": (
                        store.versions["1"]["receipt_sha256"]
                        if name == "challenger"
                        else active["receipt_sha256"]
                        if active
                        else None
                    ),
                },
                measure,
            )
        if active is None:
            atomic_json(output / "active.json", store.versions["1"])
        with Staging(store, fail_green=fault == "activation_failure") as staging:
            shadow = staging.shadow(policy.minimum_shadow_records)
            evidence = {
                **current,
                **{"anchor_" + k: v for k, v in original.items()},
                "schema": "PASS",
                "lineage": "PASS",
                "tests": "PASS",
                "contract": "PASS",
                "shadow": shadow["status"],
                "evaluation_role": "ct_evaluation",
                "records": len(y_new),
                "dummy_ap": float(y_new.mean()),
                "anchor_dummy_ap": float(y_anchor.mean()),
                "champion_p95": shadow["champion_p95"],
                "challenger_p95": shadow["challenger_p95"],
                "shadow_proof": shadow,
            }
            result = store.promote(evidence, policy, staging)
            result.update(
                training_started=True,
                event_sha256=event_hash,
                evaluation_sha256=origin["evaluation_sha256"],
                shadow=shadow,
                final_http=staging.confirm(store.state()["champion"]),
                incidents=staging.incidents,
            )
        if result["status"] == "PROMOTED":
            atomic_json(output / "active.json", store.versions["2"])
        write_new(result_path, result)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inbox", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--checks", type=Path, required=True)
    parser.add_argument("--checks-sha256", required=True)
    parser.add_argument("--policy", type=Path, default=ROOT / "configs/lifecycle.yaml")
    parser.add_argument("--polls", type=int, default=1)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute or not 1 <= args.polls <= 100:
        parser.error("Explicit --execute and 1..100 bounded polls required")
    proof = verify_checks(args.checks, args.checks_sha256)
    proof.update(status="PASS", receipt_sha256=args.checks_sha256)
    policy = LifecyclePolicy.load(args.policy)
    for index in range(args.polls):
        for path in sorted(args.inbox.glob("*/event-*.json")):
            if not re.fullmatch(r"event-[0-9a-f]{64}\.json", path.name):
                raise ValueError("Invalid event name")
            print(json.dumps(process_event(path, args.output, policy, proof)), flush=True)
        if index + 1 < args.polls:
            time.sleep(2)


if __name__ == "__main__":
    main()
