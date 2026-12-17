"""Aggregate complete windows without fitting models or accessing evaluation holdouts."""

import hashlib
import json
import math
from dataclasses import asdict, dataclass

import numpy as np
import yaml
from pydantic import ValidationError
from sklearn.metrics import average_precision_score, recall_score

from src.data.schema import CATEGORIES
from src.serving_contract import API_TO_MODEL, BankRecord


@dataclass(frozen=True)
class MonitoringPolicy:
    """Fixed demo thresholds; changing the policy starts a new monitoring sequence."""

    minimum_records: int = 50
    minimum_labels: int = 50
    age_psi_threshold: float = 0.2
    category_distance_threshold: float = 0.2
    drift_fraction_threshold: float = 0.3
    maximum_window_gap_seconds: float = 900

    def __post_init__(self):
        for value in (self.minimum_records, self.minimum_labels):
            if type(value) is not int or value < 2:
                raise ValueError("Monitoring requires at least two records/labels")
        for value in (self.age_psi_threshold, self.maximum_window_gap_seconds):
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError("Monitoring thresholds must be finite and positive")
        for value in (self.category_distance_threshold, self.drift_fraction_threshold):
            if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= 1:
                raise ValueError("Invalid monitoring ratio threshold")

    @classmethod
    def load(cls, path):
        return cls(**yaml.safe_load(path.read_text(encoding="utf-8")))


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def drift(reference, current, policy):
    """Use fixed age bins and full schema categories, never bins fitted to an evaluation window."""
    if min(len(reference), len(current)) < policy.minimum_records:
        return None, {}
    edges = [0, 25, 40, 60, 121]
    ref = np.histogram([r["age_years"] for r in reference], bins=edges)[0].astype(float)
    cur = np.histogram([r["age_years"] for r in current], bins=edges)[0].astype(float)
    # Add a fixed pseudocount to empty cells; record the formula and bins in documentation.
    ref, cur = (ref + 0.5) / (ref.sum() + 2), (cur + 0.5) / (cur.sum() + 2)
    psi = float(np.sum((cur - ref) * np.log(cur / ref)))
    measures = {
        "age_years": {"measure": "psi", "value": psi, "drifted": psi > policy.age_psi_threshold}
    }
    for api, feature in API_TO_MODEL.items():
        if feature not in CATEGORIES:
            continue
        distance = 0.5 * sum(
            abs(
                sum(r[api] == c for r in reference) / len(reference)
                - sum(r[api] == c for r in current) / len(current)
            )
            for c in CATEGORIES[feature]
        )
        measures[api] = {
            "measure": "total_variation",
            "value": distance,
            "drifted": distance > policy.category_distance_threshold,
        }
    return sum(item["drifted"] for item in measures.values()) / len(measures), measures


def evaluate_window(window, reference, policy, *, previous=None):
    """Require aligned scores/labels; publish quality only for enough labelled valid predictions.

    An operator supplies complete event-time windows. Invalid records may have no score.
    Delayed labels must be joined upstream by record ID; this function never guesses alignment.
    """
    if reference["source_role"] not in {"train", "synthetic_train"}:
        raise ValueError("Reference must come from training, never final_test or replay")
    baseline = [BankRecord.model_validate(r).model_dump() for r in reference["records"]]
    rows = window["records"]
    scores = window["probabilities"]
    labels = window.get("labels")
    if labels is None:
        labels = [None] * len(rows)
    if not rows or len(rows) != len(scores) or len(rows) != len(labels):
        raise ValueError("Records, probabilities and labels must align exactly")
    start, end = window["start_time"], window["end_time"]
    if (
        any(type(t) not in (int, float) or not math.isfinite(t) for t in (start, end))
        or not 0 <= start < end
    ):
        raise ValueError("Invalid window time range")
    for name in ("window_id", "model_name", "model_version"):
        value = window[name]
        if (
            not isinstance(value, str)
            or not value
            or len(value) > 128
            or not all(c.isalnum() or c in "-_." for c in value)
        ):
            raise ValueError("Invalid bounded window/model identifier")
    threshold = window["decision_threshold"]
    if (
        type(threshold) not in (float, int)
        or not math.isfinite(threshold)
        or not 0 <= threshold <= 1
    ):
        raise ValueError("Invalid recorded decision threshold")
    valid, observed, predicted = [], [], []
    missing, unknown, invalid = 0, 0, 0
    for row, score, label in zip(rows, scores, labels, strict=True):
        if not isinstance(row, dict):
            raise ValueError("Expected record objects")
        missing += sum(row.get(name) is None for name in API_TO_MODEL)
        unknown += sum(row.get(name) == "unknown" for name in API_TO_MODEL)
        if label is not None and (type(label) is not int or label not in {0, 1}):
            raise ValueError("Labels must be explicit binary integers or unavailable")
        try:
            parsed = BankRecord.model_validate(row).model_dump()
        except ValidationError:
            invalid += 1
            if score is not None:
                raise ValueError("Schema-invalid records cannot have trusted predictions") from None
            continue
        valid.append(parsed)
        if score is None:
            continue
        if type(score) not in (float, int) or not math.isfinite(score) or not 0 <= score <= 1:
            raise ValueError("Invalid probability")
        if label is not None:
            observed.append(label)
            predicted.append(score)
    reference_sha = canonical_hash(reference)
    fraction, measures = drift(baseline, valid, policy)
    drifted = fraction is not None and fraction > policy.drift_fraction_threshold
    streak = int(drifted)
    if previous is not None:
        if (
            previous["schema_version"] != 1
            or previous["reference_sha256"] != reference_sha
            or previous["policy"] != asdict(policy)
            or previous["model_name"] != window["model_name"]
            or previous["model_version"] != window["model_version"]
            or previous["window_id"] == window["window_id"]
            or start < previous["end_time"]
            or previous["decision_threshold"] != threshold
        ):
            raise ValueError("Incompatible, duplicate or overlapping monitoring window")
        if drifted and start - previous["end_time"] <= policy.maximum_window_gap_seconds:
            streak += previous["metrics"]["drift_streak"]
    metrics = {
        "records": len(rows),
        "unknown_ratio": unknown / (len(rows) * len(API_TO_MODEL)),
        "missing_ratio": missing / (len(rows) * len(API_TO_MODEL)),
        "invalid_ratio": invalid / len(rows),
        "drift_fraction": fraction,
        "drift_streak": streak,
        "labels": len(observed),
        "average_precision": None,
        "recall": None,
        "top10_yield": None,
        "top10_lift": None,
    }
    quality = "insufficient_labels"
    if len(observed) >= policy.minimum_labels and len(set(observed)) == 2:
        y, p = np.asarray(observed), np.asarray(predicted)
        count = math.ceil(0.1 * len(y))
        # Stable ties preserve input order; no tuning of the top-k boundary.
        top = np.argsort(-p, kind="stable")[:count]
        campaign_yield = float(np.mean(y[top]))
        metrics.update(
            average_precision=float(average_precision_score(y, p)),
            recall=float(recall_score(y, p >= threshold)),
            top10_yield=campaign_yield,
            top10_lift=campaign_yield / float(y.mean()),
        )
        quality = "labelled"
    elif len(observed) >= policy.minimum_labels:
        quality = "single_class_unavailable"
    return {
        "schema_version": 1,
        **{
            key: window[key]
            for key in ("window_id", "model_name", "model_version", "start_time", "end_time")
        },
        "decision_threshold": threshold,
        "reference_sha256": reference_sha,
        "policy": asdict(policy),
        "quality_status": quality,
        "metrics": metrics,
        "drift_features": measures,
        "data_role": reference["source_role"],
    }


def markdown_report(report):
    """Render aggregate evidence only; no record data or individual predictions."""
    rows = "\n".join(
        f"| {key} | {value if value is not None else 'unavailable'} |"
        for key, value in report["metrics"].items()
    )
    return (
        f"# Monitoring: {report['window_id']}\n\n"
        f"Model: {report['model_name']} v{report['model_version']}. "
        f"Quality: {report['quality_status']}.\n\n"
        f"| Metric | Value |\n| --- | --- |\n{rows}\n\n"
        "Drift is a distribution signal, not proof of quality degradation.\n"
    )
