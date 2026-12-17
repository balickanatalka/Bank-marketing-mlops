"""Proxy assumptions and immutable quality/sample-size policy; no workstation data."""

import copy
import time

import numpy as np
import pytest
from sklearn.metrics import average_precision_score

from src.continuous_training import LifecyclePolicy, quality_gate, validate_training_event
from src.quality_estimation import APProxy, probabilities, subgroup_metrics, wilson


def good_evidence():
    return {
        **dict.fromkeys(("schema", "lineage", "tests", "contract", "shadow"), "PASS"),
        "evaluation_role": "ct_evaluation",
        "records": 200,
        "champion": {"average_precision": 0.8, "recall": 0.5},
        "challenger": {"average_precision": 0.81, "recall": 0.5},
        "anchor_champion": {"average_precision": 0.8, "recall": 0.5},
        "anchor_challenger": {"average_precision": 0.8, "recall": 0.5},
        "dummy_ap": 0.2,
        "anchor_dummy_ap": 0.2,
        "shadow_proof": {"completed": 200, "unique": 200, "failed": 0, "skipped": 0},
        "champion_p95": 0.01,
        "challenger_p95": 0.011,
    }


def test_complete_evidence_passes_without_relaxing_legacy_nonregression():
    assert quality_gate(good_evidence(), LifecyclePolicy())["eligible"]


@pytest.mark.parametrize(
    "fault",
    [
        "schema",
        "lineage",
        "tests",
        "contract",
        "shadow",
        "low_support",
        "holdout",
        "new_ap",
        "new_recall",
        "anchor_ap",
        "anchor_recall",
        "dummy",
        "anchor_dummy",
        "nan",
        "missing_metrics",
        "latency",
        "missing_latency",
        "few_shadow",
        "skipped_shadow",
    ],
)
def test_each_missing_failed_or_regressing_gate_blocks(fault):
    evidence = copy.deepcopy(good_evidence())
    if fault in {"schema", "lineage", "tests", "contract", "shadow"}:
        evidence[fault] = "SKIP"
    if fault == "low_support":
        evidence["records"] = 99
    if fault == "holdout":
        evidence["evaluation_role"] = "replay"
    if fault == "new_ap":
        evidence["challenger"]["average_precision"] = 0.799
    if fault == "new_recall":
        evidence["challenger"]["recall"] = 0.499
    if fault == "anchor_ap":
        evidence["anchor_challenger"]["average_precision"] = 0.799
    if fault == "anchor_recall":
        evidence["anchor_challenger"]["recall"] = 0.499
    if fault == "dummy":
        evidence["dummy_ap"] = 0.9
    if fault == "anchor_dummy":
        evidence["anchor_dummy_ap"] = 0.9
    if fault == "nan":
        evidence["champion"]["average_precision"] = float("nan")
    if fault == "missing_metrics":
        evidence["challenger"] = None
    if fault == "latency":
        evidence["challenger_p95"] = 0.501
    if fault == "missing_latency":
        evidence.pop("champion_p95")
    if fault == "few_shadow":
        evidence["shadow_proof"]["completed"] = 199
    if fault == "skipped_shadow":
        evidence["shadow_proof"]["skipped"] = 1
    result = quality_gate(evidence, LifecyclePolicy())
    assert result["eligible"] is False and result["reasons"]


@pytest.mark.parametrize(
    "values", [[], [float("nan")], [float("inf")], [-0.1], [1.01], [[0.5]], [True], ["0.5"]]
)
def test_invalid_probabilities_are_not_estimated(values):
    with pytest.raises(ValueError):
        probabilities(values)


def test_proxy_is_label_free_deterministic_and_concept_shift_can_break_it():
    scores = np.r_[np.full(100, 0.1), np.full(100, 0.9)]
    labels = np.r_[np.zeros(100, dtype=int), np.ones(100, dtype=int)]
    proxy = APProxy.fit(scores, labels)
    prediction = proxy.estimate(scores)
    assert prediction == proxy.estimate(scores)
    assert prediction["kind"] == "estimated_not_observed"
    assert prediction["estimated_average_precision"] > 0.9
    assert (
        abs(prediction["estimated_average_precision"] - average_precision_score(1 - labels, scores))
        > 0.3
    )
    assert proxy.estimate(scores) == prediction  # No target feedback or re-calibration.


def test_proxy_requires_sufficient_calibration_and_both_classes():
    with pytest.raises(ValueError):
        APProxy.fit([0.5] * 99, [0, 1] * 49 + [0])
    with pytest.raises(ValueError):
        APProxy.fit([0.5] * 100, [0] * 100)
    with pytest.raises(ValueError):
        APProxy.fit([0.5] * 100, [True] * 100)


def test_subgroup_denominators_intervals_and_unavailable_precision():
    labels = [0, 1] * 100
    result = subgroup_metrics(labels, [0.1, 0.9] * 100, draws=50)
    assert result["support"] == 200 and result["positive"] == 100
    assert result["average_precision"] == 1 and result["ap_interval_95"] == [1, 1]
    assert result["recall_interval_95"][0] < result["recall"] == 1
    zero = subgroup_metrics(labels, [0.1] * 200, draws=50)
    assert zero["precision"] is None and zero["precision_interval_95"] is None
    assert zero["recall"] == 0
    assert wilson(0, 0) is None
    assert 0 < wilson(0, 100)[1] < 0.05
    assert subgroup_metrics([0, 1] * 5, [0.1, 0.9] * 5)["average_precision"] is None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"minimum_evaluation_records": 99},
        {"minimum_shadow_records": 199},
        {"maximum_ap_drop": 0.01},
        {"decision_threshold": 0.6},
        {"challenger_c": float("nan")},
    ],
)
def test_policy_rejects_weakened_or_nonfinite_gates(kwargs):
    with pytest.raises(ValueError):
        LifecyclePolicy(**kwargs)


def test_cohort_overlap_is_rejected_before_training(tmp_path):
    from scripts.demo_lesson12 import synthetic_event
    from scripts.watch_lesson12 import load_json

    event = synthetic_event(tmp_path / "event")
    training = load_json(event.parent / "training.json")
    evaluation = load_json(event.parent / "evaluation.json")
    anchor = load_json(event.parent / "anchor.json")
    validate_training_event(training, evaluation, anchor, LifecyclePolicy(), now=time.time())
    evaluation["rows"][0]["row_id"] = training["rows"][0]["row_id"]
    with pytest.raises(ValueError, match="overlap"):
        validate_training_event(training, evaluation, anchor, LifecyclePolicy(), now=time.time())


@pytest.mark.parametrize(
    "changed", ["uv.lock", "src/data/schema.py", "scripts/promotion_state.py", "runtime"]
)
def test_qualification_expires_after_gate_dependency_or_runtime_change(
    tmp_path, monkeypatch, changed
):
    import json
    import time
    import xml.etree.ElementTree as ET

    from scripts import watch_lesson12 as watcher

    repository = watcher.ROOT
    assert {"uv.lock", "src/data/schema.py", "scripts/promotion_state.py"} <= set(
        watcher.CHECK_SOURCES
    )
    hashes = {}
    for name in watcher.CHECK_SOURCES:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((repository / name).read_bytes())
        hashes[name] = watcher.sha256(target)
    junit = tmp_path / "tests.xml"
    suite = ET.Element("testsuite")
    modules = ["test_lifecycle_quality", "test_lifecycle_execution", "test_drift_trigger"]
    for index in range(12):
        ET.SubElement(suite, "testcase", classname=modules[index % 3], name=f"fixture_{index}")
    ET.ElementTree(suite).write(junit)
    proof = {
        "created_at": time.time(),
        "pytest_exit": 0,
        "ruff_exit": 0,
        "junit": "tests.xml",
        "junit_sha256": watcher.sha256(junit),
        "source_sha256": hashes,
        "runtime": watcher.runtime_identity(),
    }
    receipt = tmp_path / "checks.json"
    receipt.write_text(json.dumps(proof))
    anchor = watcher.sha256(receipt)
    monkeypatch.setattr(watcher, "ROOT", tmp_path)
    watcher.verify_checks(receipt, anchor)
    if changed == "runtime":
        monkeypatch.setattr(watcher, "runtime_identity", lambda: {"changed": True})
    else:
        (tmp_path / changed).write_text("changed after qualification")
    with pytest.raises(ValueError, match="changed"):
        watcher.verify_checks(receipt, anchor)
