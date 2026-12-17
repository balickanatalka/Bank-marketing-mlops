"""Read-only UCI replay evaluation: freeze label-free estimates, then reveal outcomes once."""

import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits

from src.config import ROOT
from src.lifecycle_artifacts import sha256, write_new
from src.monitoring_report import MonitoringPolicy, drift
from src.quality_estimation import APProxy, subgroup_metrics
from src.serving_contract import API_TO_MODEL


def as_api(frame):
    return [
        {api: row[feature] for api, feature in API_TO_MODEL.items()}
        for row in frame.to_dict("records")
    ]


def replay(output, *, window_size=1000):
    """The preselected historical reference model is never retrained or chosen on replay."""
    output = Path(output).resolve()
    if not output.is_relative_to(ROOT / "artifacts/lesson12") or window_size < 100:
        raise ValueError("Use a new isolated output directory and windows >=100")
    output.mkdir(parents=True, exist_ok=False)
    model_path = ROOT / "artifacts/models/model.joblib"
    metadata_path = ROOT / "artifacts/models/training_metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    manifest_path = ROOT / "data/processed/metadata.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (
        sha256(model_path) != metadata["model_sha256"]["model"]
        or manifest["raw_sha256"] != metadata["raw_sha256"]
    ):
        raise ValueError("Frozen reference model/data lineage mismatch")
    sources = {
        "model": sha256(model_path),
        "model_metadata": sha256(metadata_path),
        "splits": sha256(manifest_path),
    }
    for role in ("train", "validation", "replay"):
        path = ROOT / f"data/processed/{role}.csv"
        if sha256(path) != manifest["splits"][role]["sha256"]:
            raise ValueError("Frozen split checksum mismatch")
        sources[role] = sha256(path)
    fields = list(API_TO_MODEL.values())
    # This file is trusted local coursework output, bound by its historical recorded hash.
    model = joblib.load(model_path)
    calibration = pd.read_csv(ROOT / "data/processed/validation.csv", usecols=[*fields, "y"])
    features = pd.read_csv(ROOT / "data/processed/replay.csv", usecols=fields)[fields]
    reference = as_api(pd.read_csv(ROOT / "data/processed/train.csv", usecols=fields)[fields])
    with threadpool_limits(limits=1):
        calibration_scores = model.predict_proba(calibration[fields])[:, 1]
        scores = model.predict_proba(features)[:, 1]
    proxy = APProxy.fit(calibration_scores, (calibration.y == "yes").astype(int).to_numpy())
    write_new(
        output / "calibration.json",
        {
            "role": "validation",
            "source_sha256": sources["validation"],
            "positive": proxy.positive,
            "negative": proxy.negative,
            "seed": proxy.seed,
        },
    )
    pending = []
    for index, start in enumerate(range(0, len(features), window_size)):
        stop = min(start + window_size, len(features))
        prediction = scores[start:stop]
        estimate = proxy.estimate(prediction)
        fraction, measures = drift(reference, as_api(features.iloc[start:stop]), MonitoringPolicy())
        sealed = {
            "window": index,
            "start_inclusive": start,
            "end_exclusive": stop,
            "source_row_start": manifest["splits"]["replay"]["start_inclusive"] + start,
            "prediction_sha256": hashlib.sha256(prediction.astype("<f8").tobytes()).hexdigest(),
            "labels_used": False,
            "estimate": estimate,
            "drift_fraction": fraction,
            "drift_features": measures,
        }
        path = output / f"unlabelled-{index:02d}.json"
        write_new(path, sealed)
        pending.append((start, stop, path, sha256(path)))
    # No replay target column is materialized until every prediction/estimate has been sealed.
    labels = (
        (pd.read_csv(ROOT / "data/processed/replay.csv", usecols=["y"]).y == "yes")
        .astype(int)
        .to_numpy()
    )
    comparisons = []
    for index, (start, stop, path, digest) in enumerate(pending):
        if sha256(path) != digest:
            raise ValueError("Pre-label estimate was modified")
        frozen = json.loads(path.read_text())
        truth = (
            float(average_precision_score(labels[start:stop], scores[start:stop]))
            if len(np.unique(labels[start:stop])) == 2
            else None
        )
        item = {
            "window": index,
            "records": stop - start,
            "positive": int(labels[start:stop].sum()),
            "estimated_ap": frozen["estimate"]["estimated_average_precision"],
            "observed_ap": truth,
            "absolute_error": abs(truth - frozen["estimate"]["estimated_average_precision"])
            if truth is not None
            else None,
            "prelabel_receipt_sha256": digest,
            "drift_fraction": frozen["drift_fraction"],
        }
        write_new(output / f"labelled-{index:02d}.json", item)
        comparisons.append(item)
    subgroups = {}
    masks = {
        "age_under_40": (features.age < 40).to_numpy(),
        "age_40_59": ((features.age >= 40) & (features.age < 60)).to_numpy(),
        "age_60_plus": (features.age >= 60).to_numpy(),
        "education_university": (features.education == "university.degree").to_numpy(),
        "education_other_known": (
            ~features.education.isin(["university.degree", "unknown"])
        ).to_numpy(),
        "education_unknown": (features.education == "unknown").to_numpy(),
    }
    for name, mask in masks.items():
        if mask.any():
            subgroups[name] = subgroup_metrics(labels[mask], scores[mask])
    # Fixed feature corruption, never written back to replay or used to select/train models.
    simulations = []
    for start in (0, window_size):
        shifted = features.iloc[start : start + window_size].copy()
        for column in ("job", "marital", "education", "default", "housing", "loan"):
            shifted[column] = "unknown"
        fraction, measures = drift(reference, as_api(shifted), MonitoringPolicy())
        simulations.append(
            {"records": len(shifted), "drift_fraction": fraction, "features": measures}
        )
    errors = [row["absolute_error"] for row in comparisons if row["absolute_error"] is not None]
    report = {
        "status": "PASS",
        "scope": "read_only_monitoring_evaluation_not_model_selection",
        "model": "historical_preselected_logistic_reference",
        "sources_sha256": sources,
        "records": len(labels),
        "windows": comparisons,
        "proxy_mean_absolute_error": float(np.mean(errors)),
        "subgroups": subgroups,
        "fixed_corruption_simulations": simulations,
        "response": (
            "investigate source and labelled quality; "
            "no replay training, promotion or threshold tuning"
        ),
        "limitations": [
            "calibration stationarity is unverified",
            "model-based interval is not a coverage guarantee",
            "historical observational subgroup gaps are not a causal fairness audit",
        ],
    }
    write_new(output / "report.json", report)
    (output / "report.md").write_text(
        "# UCI replay: one frozen reference model\n\n"
        f"Records: {len(labels)}; proxy AP mean absolute error: "
        f"{report['proxy_mean_absolute_error']:.6f}.\n\n"
        "| Window | n | Estimated AP | Observed AP | Absolute error |\n"
        "| --- | --- | --- | --- | --- |\n"
        + "\n".join(
            f"| {r['window']} | {r['records']} | {r['estimated_ap']:.6f} "
            f"| {r['observed_ap']} | {r['absolute_error']} |"
            for r in comparisons
        )
        + "\n\nEvaluation only. No replay tuning or retraining. "
        "See report.json for subgroup intervals.\n",
        encoding="utf-8",
    )
    if (
        any(
            sha256(ROOT / f"data/processed/{role}.csv") != sources[role]
            for role in ("train", "validation", "replay")
        )
        or sha256(model_path) != sources["model"]
    ):
        raise ValueError("Protected source changed during replay evaluation")
    return {
        "status": "PASS",
        "output": str(output),
        "records": len(labels),
        "proxy_mae": report["proxy_mean_absolute_error"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        parser.error("Explicit --execute required to consume frozen replay for evaluation")
    print(json.dumps(replay(args.output)))


if __name__ == "__main__":
    main()
