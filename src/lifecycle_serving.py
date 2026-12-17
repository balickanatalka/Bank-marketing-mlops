"""Explicit local CT model factory using the unchanged HTTP v1 prediction contract."""

import os
from pathlib import Path

from src.lifecycle_artifacts import load_model
from src.registry import input_schema
from src.serving import checked_model
from src.serving import create_app as serving_app


def create_app(directory=None, receipt_sha256=None):
    """Missing/invalid CT evidence keeps readiness at 503 through the existing API lifecycle."""

    def loader():
        bundle = Path(directory or os.environ["BANK_CT_BUNDLE"])
        anchor = receipt_sha256 or os.environ["BANK_CT_RECEIPT_SHA256"]
        model, metadata, receipt = load_model(bundle, anchor)
        return checked_model(
            model,
            {
                "schema": input_schema(metadata["features"]),
                "parameters": {"decision_threshold": metadata["decision_threshold"]},
            },
            receipt["model_name"],
            receipt["model_version"],
        )

    return serving_app(model_loader=loader)
