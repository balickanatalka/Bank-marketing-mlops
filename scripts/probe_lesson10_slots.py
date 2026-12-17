"""One-shot internal client for the existing API; never starts an API or changes models."""

import json
import math
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from src.serving_contract import ErrorResponse, HealthResponse, PredictRequest, PredictResponse


def request(slot: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    """Reach only a fixed Compose DNS name, without host proxies or arbitrary targets."""
    if slot not in {"blue", "green"} or path not in {
        "/health/live",
        "/health/ready",
        "/v1/predict",
    }:
        raise ValueError("Unexpected internal probe target")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"http://{slot}:8000{path}", data=data, headers={"Content-Type": "application/json"}
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=3) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


def compatibility(config: dict) -> dict:
    """Load both pinned bundles using the image's unchanged serving implementation."""
    from src.serving import checked_model, score
    from src.serving_bundle import load_bundle

    result = {}
    body = PredictRequest.model_validate(config["request"])
    for slot in ("blue", "green"):
        expected = config["models"][slot]
        model, metadata, receipt = load_bundle(Path("/models") / slot, expected["receipt_sha256"])
        if (
            receipt["model_version"] != expected["version"]
            or metadata["source_model_sha256"] != expected["source_model_sha256"]
            or metadata["data_manifest"]["sha256"] != config["dataset_sha256"]
        ):
            raise ValueError("Image/bundle identity mismatch")
        loaded = checked_model(model, metadata, receipt["model_name"], receipt["model_version"])
        predictions = [p.model_dump() for p in score(loaded, body)]
        result[slot] = {
            "version": loaded.version,
            "model_name": loaded.name,
            "source_model_sha256": metadata["source_model_sha256"],
            "preprocessing_sha256": metadata["preprocessing_sha256"],
            "predictions": predictions,
            "dependencies": metadata["dependencies"],
        }
    return result


def check_slot(slot: str, expected: dict, body: dict) -> dict:
    """Check health, v1 output, model identity and rejected input through real HTTP."""
    if expected.get("unavailable"):
        try:
            request(slot, "/health/live")
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            return {"reachable": False, "expected_unavailable": True}
        raise ValueError("Stopped slot unexpectedly reachable")
    status, payload = request(slot, "/health/live")
    if status != 200 or HealthResponse.model_validate(payload).status != "alive":
        raise ValueError("Incorrect liveness")
    ready, payload = request(slot, "/health/ready")
    wanted = expected.get("ready_status", 200)
    if ready != wanted:
        raise ValueError("Incorrect readiness")
    if wanted == 200:
        if HealthResponse.model_validate(payload).status != "ready":
            raise ValueError("Incorrect readiness payload")
    else:
        if ErrorResponse.model_validate(payload).error != "model_unavailable":
            raise ValueError("Incorrect missing-model readiness error")
    prediction_status, payload = request(slot, "/v1/predict", body)
    if prediction_status != wanted:
        raise ValueError("Incorrect prediction status")
    result = {"reachable": True, "live_status": status, "ready_status": ready}
    if wanted == 200:
        response = PredictResponse.model_validate(payload)
        if response.model_version != expected["version"]:
            raise ValueError("Wrong model version")
        if response.model_name != expected["model_name"] or response.mode != "demonstration":
            raise ValueError("Wrong model name or mode")
        predictions = [p.model_dump() for p in response.predictions]
        if len(predictions) != len(expected["predictions"]):
            raise ValueError("Wrong prediction count")
        for actual, recorded in zip(predictions, expected["predictions"], strict=True):
            if actual["class_label"] != recorded["class_label"] or not math.isclose(
                actual["probability_yes"], recorded["probability_yes"], abs_tol=1e-10
            ):
                raise ValueError("HTTP predictions differ from verified bundle")
        result.update(model_version=response.model_version, predictions=predictions)
    else:
        if ErrorResponse.model_validate(payload).error != "model_unavailable":
            raise ValueError("Incorrect missing-model prediction error")
        result["prediction_status"] = prediction_status
    invalid_status, invalid = request(slot, "/v1/predict", {"records": []})
    if invalid_status != 422 or ErrorResponse.model_validate(invalid).error != "invalid_request":
        raise ValueError("API input validation was weakened")
    result["invalid_input_status"] = invalid_status
    return result


def run(config: dict) -> dict:
    """Execute a bounded preflight or HTTP check on an internal, unprivileged client."""
    if os.getuid() != 10001:
        raise ValueError("Probe must not run as root")
    if config["mode"] == "compatibility":
        return {"status": "PASS", "uid": os.getuid(), "models": compatibility(config)}
    if config["mode"] != "http":
        raise ValueError("Unsupported probe mode")
    deadline = time.monotonic() + config.get("wait_seconds", 90)
    while True:
        try:
            result = {
                slot: check_slot(slot, config["models"][slot], config["request"])
                for slot in ("blue", "green")
            }
            return {"status": "PASS", "uid": os.getuid(), "slots": result}
        except (OSError, ValueError) as error:
            if time.monotonic() >= deadline:
                raise RuntimeError(f"Slot verification failed: {type(error).__name__}") from error
            time.sleep(1)


if __name__ == "__main__":
    configuration = json.loads(os.environ["BANK_DEMO_PROBE"])
    print(json.dumps(run(configuration), sort_keys=True))
