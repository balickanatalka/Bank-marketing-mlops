"""Frozen calibration and model-based AP estimates; targets are never estimator inputs."""

import math
from dataclasses import dataclass

import numpy as np
from sklearn.metrics import average_precision_score


def probabilities(values):
    """Reject absent, nonfinite or out-of-range predictions before any estimate."""
    raw = np.asarray(values)
    if raw.dtype.kind not in "fiu":
        raise ValueError("Predictions must be numeric, not coerced strings/bools")
    array = raw.astype(float)
    if (
        array.ndim != 1
        or not len(array)
        or not np.isfinite(array).all()
        or ((array < 0) | (array > 1)).any()
    ):
        raise ValueError("Expected finite one-dimensional probabilities")
    return array


def binary_labels(values, length):
    array = np.asarray(values)
    if (
        array.ndim != 1
        or len(array) != length
        or array.dtype.kind not in "iu"
        or not np.isin(array, [0, 1]).all()
    ):
        raise ValueError("Expected aligned binary integer labels")
    return array.astype(int)


@dataclass(frozen=True)
class APProxy:
    """Beta-binomial calibration fitted on validation, then frozen before monitoring.

    Samples plausible labels from calibrated score bins and reports Monte Carlo AP.
    The interval is conditional on stationarity/calibration assumptions, not a
    distribution-free confidence guarantee; concept shift can invalidate it.
    """

    positive: tuple[int, ...]
    negative: tuple[int, ...]
    seed: int = 42

    @classmethod
    def fit(cls, scores, labels, *, bins=10, seed=42):
        p = probabilities(scores)
        y = binary_labels(labels, len(p))
        if type(bins) is not int or not 2 <= bins <= 50 or len(p) < 100 or len(np.unique(y)) != 2:
            raise ValueError(
                "Calibration requires >=100 labelled rows, both classes and 2..50 fixed bins"
            )
        groups = np.minimum((p * bins).astype(int), bins - 1)
        return cls(
            tuple(int(np.sum(y[groups == i])) for i in range(bins)),
            tuple(int(np.sum(1 - y[groups == i])) for i in range(bins)),
            seed,
        )

    def estimate(self, scores, *, draws=256):
        """Accept only scores; return an estimate explicitly separated from observed quality."""
        p = probabilities(scores)
        if type(draws) is not int or not 32 <= draws <= 4096:
            raise ValueError("Use 32..4096 fixed Monte Carlo draws")
        groups = np.minimum((p * len(self.positive)).astype(int), len(self.positive) - 1)
        rng = np.random.default_rng(self.seed)
        estimates = []
        for _ in range(draws):
            calibrated = rng.beta(np.array(self.positive) + 1, np.array(self.negative) + 1)
            labels = rng.binomial(1, calibrated[groups])
            if labels.sum() == 0:
                estimates.append(0.0)
            else:
                estimates.append(float(average_precision_score(labels, p)))
        return {
            "kind": "estimated_not_observed",
            "estimated_average_precision": float(np.mean(estimates)),
            "model_interval_95": [float(x) for x in np.quantile(estimates, [0.025, 0.975])],
            "draws": draws,
            "records": len(p),
            "seed": self.seed,
            "assumption": (
                "reference calibration remains valid; cannot detect arbitrary concept shift"
            ),
        }


def wilson(successes, count):
    """Wilson 95% interval, unavailable when the relevant denominator is zero."""
    if count == 0:
        return None
    z = 1.959963984540054
    proportion = successes / count
    center = (proportion + z * z / (2 * count)) / (1 + z * z / count)
    radius = (
        z
        * math.sqrt(proportion * (1 - proportion) / count + z * z / (4 * count * count))
        / (1 + z * z / count)
    )
    return [max(0.0, center - radius), min(1.0, center + radius)]


def subgroup_metrics(
    labels, scores, *, threshold=0.5, minimum=50, minimum_class=10, draws=200, seed=42
):
    """Report support, precision/recall Wilson intervals and stratified-bootstrap AP."""
    p = probabilities(scores)
    y = binary_labels(labels, len(p))
    prediction = p >= threshold
    positives, negatives = int(y.sum()), int(len(y) - y.sum())
    true_positive = int(np.sum((y == 1) & prediction))
    predicted_positive = int(prediction.sum())
    report = {
        "support": len(y),
        "positive": positives,
        "negative": negatives,
        "recall": true_positive / positives if positives else None,
        "recall_interval_95": wilson(true_positive, positives),
        "precision": true_positive / predicted_positive if predicted_positive else None,
        "precision_interval_95": wilson(true_positive, predicted_positive),
        "average_precision": None,
        "ap_interval_95": None,
        "ap_status": "insufficient_support",
    }
    if len(y) >= minimum and min(positives, negatives) >= minimum_class:
        report["average_precision"] = float(average_precision_score(y, p))
        rng = np.random.default_rng(seed)
        positive, negative = np.flatnonzero(y), np.flatnonzero(1 - y)
        samples = []
        for _ in range(draws):
            index = np.r_[
                rng.choice(positive, len(positive), replace=True),
                rng.choice(negative, len(negative), replace=True),
            ]
            samples.append(average_precision_score(y[index], p[index]))
        report["ap_interval_95"] = [float(x) for x in np.quantile(samples, [0.025, 0.975])]
        report["ap_status"] = "available"
    return report
