"""Real MLflow/skops/API CT transitions in isolated synthetic campaigns."""

import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from scripts.demo_lesson12 import synthetic_event
from scripts.watch_lesson12 import process_event
from src.config import ROOT
from src.continuous_training import LifecyclePolicy
from src.lifecycle_artifacts import load_model, sha256, write_new
from src.lifecycle_serving import create_app
from src.monitoring_report import canonical_hash


@pytest.mark.parametrize(
    "case,expected",
    [
        ("normal", "PROMOTED"),
        ("degraded_candidate", "REJECT"),
        ("activation_failure", "ROLLED_BACK"),
        ("missing_labels", "BLOCKED"),
        ("bad_checksum", "BLOCKED"),
    ],
)
def test_new_data_transition_or_rejection(case, expected):
    root = ROOT / "artifacts/lesson12" / ("test-" + uuid4().hex)
    event = synthetic_event(root / "event", case=case)
    proof = {"status": "PASS", "source_sha256": {}, "receipt_sha256": "a" * 64}
    result = process_event(event, root / "controller", LifecyclePolicy(), proof, fault=case)
    assert result["status"] == expected
    if expected == "BLOCKED":
        assert result["training_started"] is False
        assert not list((root / "controller").glob("cycle-*/registry/registry.db"))
    else:
        assert result["training_started"] is True
        expected_version = "2" if expected == "PROMOTED" else "1"
        assert result["state"]["champion"] == expected_version
        assert result["final_http"]["status"] == 200
        assert result["final_http"]["version"] == expected_version
        if case == "activation_failure":
            assert result["incidents"][0]["version"] == "2"
            assert result["incidents"][0]["status"] == 503
        assert result["shadow"]["completed"] == result["shadow"]["unique"] == 200
        active = json.loads((root / "controller/active.json").read_text())
        _, _, receipt = load_model(active["directory"], active["receipt_sha256"])
        assert receipt["model_version"] == expected_version
        again = process_event(event, root / "controller", LifecyclePolicy(), proof)
        assert again == {"status": "ALREADY_PROCESSED", "training_started": False}
        cycle = next((root / "controller").glob("cycle-*"))
        bundle = cycle / "registry/bundles/2"
        version = json.loads((cycle / "registry/version-2.json").read_text())
        with TestClient(create_app(bundle, version["receipt_sha256"])) as client:
            assert client.get("/health/ready").status_code == 200
        (bundle / "model.skops").write_bytes(b"corrupt")
        with pytest.raises(ValueError, match="integrity"):
            load_model(bundle, version["receipt_sha256"])
        with TestClient(create_app(bundle, version["receipt_sha256"])) as client:
            assert client.get("/health/live").status_code == 200
            assert client.get("/health/ready").status_code == 503


def test_unapproved_checks_block_without_fitting():
    root = ROOT / "artifacts/lesson12" / ("test-" + uuid4().hex)
    event = synthetic_event(root / "event")
    result = process_event(event, root / "controller", LifecyclePolicy(), {"status": "SKIP"})
    assert result["status"] == "BLOCKED" and result["training_started"] is False


def test_next_event_reuses_the_committed_champion_without_refitting_it(monkeypatch):
    from sklearn.pipeline import Pipeline

    root = ROOT / "artifacts/lesson12" / ("test-" + uuid4().hex)
    first = synthetic_event(root / "first")
    proof = {"status": "PASS", "source_sha256": {}, "receipt_sha256": "a" * 64}
    result = process_event(first, root / "controller", LifecyclePolicy(), proof)
    assert result["status"] == "PROMOTED"
    active = json.loads((root / "controller/active.json").read_text())
    _, parent, _ = load_model(active["directory"], active["receipt_sha256"])
    later = root / "later"
    later.mkdir()
    event = json.loads(first.read_text())
    original_eval = json.loads((first.parent / "evaluation.json").read_text())
    for name in event["cohorts"]:
        cohort = json.loads((first.parent / name).read_text())
        if name == "training.json":
            cohort["rows"] += [
                {**row, "row_id": row["row_id"] + 1000, "event_time": row["event_time"] + 1000}
                for row in original_eval["rows"]
            ]
            cohort["labels_available_at"] += 1000
        if name == "evaluation.json":
            cohort["rows"] = [
                {**row, "row_id": row["row_id"] + 1200, "event_time": row["event_time"] + 1200}
                for row in cohort["rows"]
            ]
            cohort["labels_available_at"] += 1200
        write_new(later / name, cohort)
        event["cohorts"][name] = sha256(later / name)
    path = later / ("event-" + canonical_hash(event) + ".json")
    write_new(path, event)
    fits = []
    real_fit = Pipeline.fit

    def counted(self, x, y, **kwargs):
        fits.append(len(x))
        return real_fit(self, x, y, **kwargs)

    monkeypatch.setattr(Pipeline, "fit", counted)
    next_result = process_event(path, root / "controller", LifecyclePolicy(), proof)
    assert next_result["status"] == "PROMOTED"
    assert fits == [1000]
    cycle = root / "controller" / ("cycle-" + canonical_hash(event)[:16])
    prior = json.loads((cycle / "registry/version-1.json").read_text())
    _, metadata, _ = load_model(prior["directory"], prior["receipt_sha256"])
    assert metadata["parent_receipt_sha256"] == active["receipt_sha256"]
    assert metadata["training_sha256"] == parent["training_sha256"]
