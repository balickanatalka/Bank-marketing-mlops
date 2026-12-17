"""Pure fail-closed CT data checks and comparison gates, separate from legacy registry rules."""

import math
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
import yaml
from sklearn.metrics import average_precision_score, recall_score

from src.registry import input_schema, validate_input
from src.serving_contract import API_TO_MODEL


@dataclass(frozen=True)
class LifecyclePolicy:
    seed: int = 42
    minimum_training_records: int = 200
    minimum_evaluation_records: int = 100
    minimum_class_records: int = 10
    minimum_shadow_records: int = 200
    maximum_p95_seconds: float = 0.5
    maximum_latency_ratio: float = 1.25
    latency_noise_seconds: float = 0.005
    maximum_ap_drop: float = 0.0
    decision_threshold: float = 0.5
    challenger_c: float = 0.5
    proxy_bins: int = 10
    proxy_draws: int = 256
    subgroup_minimum_records: int = 50
    subgroup_minimum_class_records: int = 10
    bootstrap_draws: int = 200

    def __post_init__(self):
        for name in (
            "seed",
            "minimum_training_records",
            "minimum_evaluation_records",
            "minimum_class_records",
            "minimum_shadow_records",
            "proxy_bins",
            "proxy_draws",
            "subgroup_minimum_records",
            "subgroup_minimum_class_records",
            "bootstrap_draws",
        ):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"Invalid integer lifecycle policy: {name}")
        if (
            self.minimum_evaluation_records < 100
            or self.minimum_shadow_records < 200
            or self.minimum_training_records < 200
        ):
            raise ValueError("Do not weaken the recorded sample-size gates")
        if (
            type(self.maximum_ap_drop) not in (int, float)
            or self.maximum_ap_drop != 0
            or self.decision_threshold != 0.5
        ):
            raise ValueError("Keep strict non-regression and the fixed threshold 0.5")
        for name in (
            "maximum_p95_seconds",
            "maximum_latency_ratio",
            "challenger_c",
            "latency_noise_seconds",
        ):
            value = getattr(self, name)
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"Invalid finite positive lifecycle policy: {name}")

    @classmethod
    def load(cls, path):
        return cls(**yaml.safe_load(path.read_text(encoding="utf-8")))

    def document(self):
        return asdict(self)


def validate_cohort(cohort, role, minimum, *, now):
    """Require labelled source rows; public inference schema is reused without target leakage."""
    if cohort["role"] != role or role not in {"ct_train", "ct_evaluation", "anchor_validation"}:
        raise ValueError("Holdouts/replay are monitoring-only, never CT inputs")
    rows = cohort["rows"]
    if len(rows) < minimum:
        raise ValueError("Insufficient cohort")
    ids, times = [], []
    for row in rows:
        if set(row) != set(API_TO_MODEL.values()) | {"row_id", "event_time", "y"}:
            raise ValueError("Unexpected cohort fields")
        if type(row["row_id"]) is not int or row["row_id"] < 0:
            raise ValueError("Invalid source row identity")
        if type(row["event_time"]) not in (int, float) or not math.isfinite(row["event_time"]):
            raise ValueError("Invalid source event time")
        if type(row["y"]) is not int or row["y"] not in {0, 1}:
            raise ValueError("Labels absent or invalid; no training permitted")
        ids.append(row["row_id"])
        times.append(row["event_time"])
    available = cohort["labels_available_at"]
    if (
        type(available) not in (int, float)
        or not math.isfinite(available)
        or not max(times) <= available <= now
    ):
        raise ValueError("Labels have not arrived")
    if len(set(ids)) != len(ids) or times != sorted(times):
        raise ValueError("Duplicate identities or unordered cohort")
    frame = pd.DataFrame([{name: row[name] for name in API_TO_MODEL.values()} for row in rows])
    validate_input(frame, input_schema(list(API_TO_MODEL.values())))
    y = pd.Series([row["y"] for row in rows])
    if y.nunique() != 2:
        raise ValueError("Both target classes required")
    return frame, y


def validate_training_event(training, evaluation, anchor, policy, *, now):
    """Reject overlaps and temporal look-ahead before the fit callback can run."""
    train = validate_cohort(training, "ct_train", policy.minimum_training_records, now=now)
    test = validate_cohort(evaluation, "ct_evaluation", policy.minimum_evaluation_records, now=now)
    validation = validate_cohort(
        anchor, "anchor_validation", policy.minimum_evaluation_records, now=now
    )
    sets = [{row["row_id"] for row in source["rows"]} for source in (training, evaluation, anchor)]
    if any(sets[i] & sets[j] for i, j in ((0, 1), (0, 2), (1, 2))):
        raise ValueError("Training/evaluation/anchor overlap")
    if max(row["event_time"] for row in training["rows"]) >= min(
        row["event_time"] for row in evaluation["rows"]
    ):
        raise ValueError("Training must precede the new evaluation window")
    for _, labels in (train, test, validation):
        if min(int(labels.sum()), int(len(labels) - labels.sum())) < policy.minimum_class_records:
            raise ValueError("Insufficient class support")
    return train, test, validation


def metrics(y, scores):
    p = np.asarray(scores, dtype=float)
    if p.shape != (len(y),) or not np.isfinite(p).all() or ((p < 0) | (p > 1)).any():
        raise ValueError("Invalid model probabilities")
    return {
        "average_precision": float(average_precision_score(y, p)),
        "recall": float(recall_score(y, p >= 0.5)),
    }


def quality_gate(evidence, policy):
    """Only complete PASS evidence may advance. Legacy validation semantics are retained."""
    reasons = []
    for name in ("schema", "lineage", "tests", "contract", "shadow"):
        if evidence.get(name) != "PASS":
            reasons.append(name)
    shadow = evidence.get("shadow_proof", {})
    if (
        not isinstance(shadow, dict)
        or type(shadow.get("completed")) is not int
        or shadow["completed"] < policy.minimum_shadow_records
        or shadow.get("unique") != shadow["completed"]
        or shadow.get("failed") != 0
        or shadow.get("skipped") != 0
    ):
        reasons.append("shadow_coverage")
    if (
        evidence.get("evaluation_role") != "ct_evaluation"
        or type(evidence.get("records")) is not int
        or evidence["records"] < policy.minimum_evaluation_records
    ):
        reasons.append("evaluation_scope")
    for key in ("champion", "challenger", "anchor_champion", "anchor_challenger"):
        values = evidence.get(key, {})
        if not isinstance(values, dict) or any(
            type(values.get(name)) not in (int, float)
            or not math.isfinite(values[name])
            or not 0 <= values[name] <= 1
            for name in ("average_precision", "recall")
        ):
            reasons.append("invalid_metrics_" + key)
    if not any(reason.startswith("invalid_metrics") for reason in reasons):
        for before, after in (("champion", "challenger"), ("anchor_champion", "anchor_challenger")):
            if any(
                evidence[after][name] < evidence[before][name]
                for name in ("average_precision", "recall")
            ):
                reasons.append("regression_" + after)
        dummy = evidence.get("dummy_ap")
        if (
            type(dummy) not in (int, float)
            or not math.isfinite(dummy)
            or not 0 <= dummy <= 1
            or evidence["challenger"]["average_precision"] <= dummy
        ):
            reasons.append("dummy_baseline")
        anchor_dummy = evidence.get("anchor_dummy_ap")
        if (
            type(anchor_dummy) not in (int, float)
            or not math.isfinite(anchor_dummy)
            or not 0 <= anchor_dummy <= 1
            or evidence["anchor_challenger"]["average_precision"] <= anchor_dummy
        ):
            reasons.append("anchor_dummy_baseline")
    before, after = evidence.get("champion_p95"), evidence.get("challenger_p95")
    if any(
        type(value) not in (int, float) or not math.isfinite(value) or value < 0
        for value in (before, after)
    ):
        reasons.append("latency_missing")
    elif after > policy.maximum_p95_seconds or after > max(
        before * policy.maximum_latency_ratio, before + policy.latency_noise_seconds
    ):
        reasons.append("latency_regression")
    return {"eligible": not reasons, "reasons": reasons, "policy": policy.document()}
