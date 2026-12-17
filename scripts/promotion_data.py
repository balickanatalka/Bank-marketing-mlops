"""Deterministic unique synthetic v1 records, independent of UCI and training holdouts."""

import hashlib
import json

from src.serving_contract import PredictRequest, example_request


def record_hash(record):
    return hashlib.sha256(
        json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def records():
    """Return 200 distinct feature vectors; no labels or quality claims are manufactured."""
    result = []
    for previous in range(4):
        for age in range(25, 75):
            body = example_request()
            item = body["records"][0]
            item.update(
                age_years=age,
                previous_contacts=previous,
                days_since_previous_contact=5 if previous else 999,
                previous_campaign_outcome="failure" if previous else "nonexistent",
            )
            result.append(PredictRequest.model_validate(body).model_dump()["records"][0])
    return result
