"""Bridge two confirmed drift windows to controlled CT on separate newly labelled cohorts."""

import argparse
import json
import time
from pathlib import Path

from scripts.demo_lesson12 import synthetic_event
from scripts.watch_lesson12 import load_json, process_event, verify_checks
from src.config import ROOT
from src.continuous_training import LifecyclePolicy
from src.lifecycle_artifacts import sha256, write_new
from src.monitoring_report import MonitoringPolicy, canonical_hash, evaluate_window
from src.serving_contract import example_request


def process_drift(
    window, previous_window, reference, event_path, output, policy, checks, *, controller
):
    """Recompute drift instead of trusting an alert flag; keep all existing CT gates intact.

    Monitoring windows never become training rows. The referenced event must still
    pass source roles, chronology, labels, checksums and consumed-evaluation checks.
    """
    monitor_policy = MonitoringPolicy.load(ROOT / "configs/monitoring.yaml")
    previous = evaluate_window(previous_window, reference, monitor_policy)
    report = evaluate_window(window, reference, monitor_policy, previous=previous)
    age = time.time() - report["end_time"]
    if (
        report["metrics"]["drift_streak"] < 2
        or report["quality_status"] != "labelled"
        or not 0 <= age <= monitor_policy.maximum_window_gap_seconds
    ):
        return {"status": "BLOCKED_NO_CONFIRMED_DRIFT", "training_started": False}
    original = load_json(event_path)
    if event_path.name != "event-" + canonical_hash(original) + ".json":
        raise ValueError("Source event integrity mismatch")
    signal = {
        "kind": "confirmed_data_drift",
        "report_sha256": canonical_hash(report),
        "previous_report_sha256": canonical_hash(previous),
        "window_ids": [previous["window_id"], report["window_id"]],
        "window_sha256": canonical_hash(window),
        "previous_window_sha256": canonical_hash(previous_window),
        "reference_sha256": canonical_hash(reference),
    }
    event = {**original, "monitoring_signal": signal}
    derived = event_path.parent / ("event-" + canonical_hash(event) + ".json")
    if not derived.exists():
        write_new(derived, event)
    elif load_json(derived) != event:
        raise ValueError("Derived drift event integrity mismatch")
    result = process_event(derived, controller, policy, checks)
    signal_path = output / ("drift-" + canonical_hash(event) + ".json")
    if not signal_path.exists():
        write_new(
            signal_path,
            {
                "signal": signal,
                "monitoring_report": report,
                "event_sha256": sha256(derived),
                "decision": result,
                "training_data_source": "separate_new_data_event",
            },
        )
    return {**result, "trigger": "confirmed_data_drift", "signal_sha256": sha256(signal_path)}


def synthetic_windows():
    """Independent monitoring fixture; its rows are never supplied to a model fit."""
    base = example_request()["records"][0]
    shifted = {
        **base,
        **{
            key: "unknown"
            for key in (
                "job",
                "marital_status",
                "education",
                "credit_default",
                "housing_loan",
                "personal_loan",
            )
        },
    }
    now = time.time()
    reference = {"source_role": "synthetic_train", "records": [base.copy() for _ in range(60)]}
    windows = [
        {
            "window_id": f"drift-{i}",
            "model_name": "synthetic-drift-reference",
            "model_version": "1",
            "decision_threshold": 0.5,
            "start_time": now - 121 + i * 61,
            "end_time": now - 61 + i * 60,
            "records": [shifted.copy() for _ in range(60)],
            "probabilities": [0.1 if n % 2 == 0 else 0.9 for n in range(60)],
            "labels": [n % 2 for n in range(60)],
        }
        for i in range(2)
    ]
    return windows[1], windows[0], reference


def main() -> None:
    """Run an explicit bounded bridge or a fully synthetic drift-to-training demonstration."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("event", "window", "previous-window", "reference"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--controller", type=Path)
    parser.add_argument("--checks", type=Path, required=True)
    parser.add_argument("--checks-sha256", required=True)
    parser.add_argument("--synthetic-demo", action="store_true")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        parser.error("Explicit --execute required")
    output = args.output.resolve()
    base = ROOT / "artifacts/lesson12"
    if output == base or not output.is_relative_to(base):
        parser.error("Use a new isolated lesson12 output directory")
    if args.controller is None and not args.synthetic_demo:
        parser.error("An explicit persistent --controller directory is required")
    controller = (args.controller or output / "controller").resolve()
    if controller == base or not controller.is_relative_to(base):
        parser.error("Controller must remain under artifacts/lesson12")
    checks = verify_checks(args.checks, args.checks_sha256)
    checks.update(status="PASS", receipt_sha256=args.checks_sha256)
    output.mkdir(parents=True, exist_ok=False)
    if args.synthetic_demo:
        window, previous, reference = synthetic_windows()
        event = synthetic_event(output / "inbox")
    else:
        if not all((args.event, args.window, args.previous_window, args.reference)):
            parser.error("Event and both monitoring windows with reference are required")
        event = args.event.resolve()
        window, previous, reference = map(
            load_json, (args.window, args.previous_window, args.reference)
        )
    result = process_drift(
        window,
        previous,
        reference,
        event,
        output,
        LifecyclePolicy.load(ROOT / "configs/lifecycle.yaml"),
        checks,
        controller=controller,
    )
    write_new(output / "decision.json", result)
    if args.synthetic_demo and result["status"] != "PROMOTED":
        raise ValueError("Synthetic drift-to-CT demonstration did not pass the unchanged gates")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
