"""Confirmed drift triggers the existing CT gates; monitoring rows never become training rows."""

from uuid import uuid4

import pytest

from scripts import trigger_drift_ct as bridge
from scripts.demo_lesson12 import synthetic_event
from src.config import ROOT
from src.continuous_training import LifecyclePolicy


def test_two_real_drift_windows_trigger_actual_controlled_training():
    output = ROOT / "artifacts/lesson12" / ("test-drift-" + uuid4().hex)
    output.mkdir(parents=True)
    event = synthetic_event(output / "inbox")
    window, previous, reference = bridge.synthetic_windows()
    proof = {"status": "PASS", "source_sha256": {}, "receipt_sha256": "a" * 64}
    result = bridge.process_drift(
        window,
        previous,
        reference,
        event,
        output,
        LifecyclePolicy(),
        proof,
        controller=output / "controller",
    )
    assert result["status"] == "PROMOTED" and result["trigger"] == "confirmed_data_drift"
    next_run = output / "next-run"
    next_run.mkdir()
    repeated = bridge.process_drift(
        window,
        previous,
        reference,
        event,
        next_run,
        LifecyclePolicy(),
        proof,
        controller=output / "controller",
    )
    assert repeated["status"] == "ALREADY_PROCESSED" and repeated["training_started"] is False


@pytest.mark.parametrize("damage", ["stable_window", "no_labels", "stale_window"])
def test_unconfirmed_signal_never_reaches_training(monkeypatch, tmp_path, damage):
    window, previous, reference = bridge.synthetic_windows()
    if damage == "stable_window":
        window["records"] = reference["records"]
    elif damage == "no_labels":
        window["labels"] = [None] * 60
    else:
        for value in (window, previous):
            value["start_time"] -= 10000
            value["end_time"] -= 10000
    monkeypatch.setattr(
        bridge, "process_event", lambda *a, **k: pytest.fail("Fit must remain blocked")
    )
    result = bridge.process_drift(
        window,
        previous,
        reference,
        tmp_path / "not-opened",
        tmp_path,
        LifecyclePolicy(),
        {},
        controller=tmp_path / "controller",
    )
    assert result["status"] == "BLOCKED_NO_CONFIRMED_DRIFT" and not result["training_started"]


def test_confirmed_drift_still_blocks_missing_training_labels():
    output = ROOT / "artifacts/lesson12" / ("test-drift-labels-" + uuid4().hex)
    output.mkdir(parents=True)
    event = synthetic_event(output / "inbox", case="missing_labels")
    window, previous, reference = bridge.synthetic_windows()
    proof = {"status": "PASS", "source_sha256": {}, "receipt_sha256": "a" * 64}
    result = bridge.process_drift(
        window,
        previous,
        reference,
        event,
        output,
        LifecyclePolicy(),
        proof,
        controller=output / "controller",
    )
    assert result["status"] == "BLOCKED" and result["training_started"] is False
