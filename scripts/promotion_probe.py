"""Internal HTTP evidence for a release: 200 unique synthetic records, no input logging."""

import json
import os
import time
import urllib.error
import urllib.request
from uuid import uuid4

from promotion_data import record_hash, records

from src.serving_contract import HealthResponse, PredictResponse, example_request


def request(host, path, body=None, request_id=None):
    if host not in {"blue", "green", "release-router"} or path not in {
        "/health/live",
        "/health/ready",
        "/v1/predict",
        "/demo/shadow-report",
    }:
        raise ValueError("Disallowed internal target")
    rid = request_id or uuid4().hex
    req = urllib.request.Request(
        f"http://{host}:8000{path}",
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", "X-Request-ID": rid},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    started = time.perf_counter()
    try:
        response = opener.open(req, timeout=5)
    except urllib.error.HTTPError as exc:
        response = exc
    with response:
        result = json.load(response)
        return {
            "status": response.code,
            "body": result,
            "request_id": response.headers.get("X-Request-ID"),
            "elapsed_ms": (time.perf_counter() - started) * 1000,
        }


def prediction(host, version):
    rid = "verify-" + uuid4().hex
    result = request(host, "/v1/predict", example_request(), rid)
    if result["status"] != 200:
        raise ValueError("Prediction unavailable")
    parsed = PredictResponse.model_validate(result["body"])
    if (
        parsed.model_version != version
        or parsed.model_name != "bank-marketing-lesson10-demo"
        or result["request_id"] != parsed.request_id
        or host == "release-router"
        and parsed.request_id != rid
    ):
        raise ValueError("HTTP model identity/request ID mismatch")
    return result


def report():
    return request("release-router", "/demo/shadow-report")["body"]


def settled():
    deadline = time.monotonic() + 10
    while True:
        result = report()
        if result["queue_depth"] == result["shadow_inflight"] == result["active_clients"] == 0:
            return result
        if time.monotonic() > deadline:
            raise ValueError("Router did not quiesce")
        time.sleep(0.01)


def shadow():
    batch = int(os.environ["BANK_PROMOTION_BATCH"])
    if not 0 <= batch < 10:
        raise ValueError("Invalid bounded shadow batch")
    initial = settled()
    previous = initial
    observations = []
    for item in records()[batch * 20 : (batch + 1) * 20]:
        hashed = record_hash(item)
        rid = "shadow-" + hashed[:32]
        response = request("release-router", "/v1/predict", {"records": [item]}, rid)
        deadline = time.monotonic() + 5
        event = None
        while True:
            current = report()
            event = next((e for e in current["recent_events"] if e["request_id"] == rid), None)
            if event or time.monotonic() > deadline:
                break
            time.sleep(0.005)
        current = settled()
        completed = bool(event and event["event"] == "shadow_comparison")
        observations.append(
            {
                "record_sha256": hashed,
                "request_id": rid,
                "status": response["status"],
                "blue_version": response["body"].get("model_version"),
                "green_version": event.get("green_version") if event else None,
                "completed": completed,
                "record_count": event.get("records", 0) if event else 0,
                "blue_ms": current["latency_ms"]["blue"]["total_ms"]
                - previous["latency_ms"]["blue"]["total_ms"],
                "green_ms": current["latency_ms"]["green"]["total_ms"]
                - previous["latency_ms"]["green"]["total_ms"],
                "client_ms": response["elapsed_ms"],
                "comparison": {
                    k: event[k]
                    for k in ["class_agreements", "mean_probability_delta", "max_probability_delta"]
                    if event and k in event
                },
            }
        )
        previous = current
    keys = set(initial["counts"]) | set(current["counts"])
    return {
        "observations": observations,
        "delta_counts": {
            k: current["counts"].get(k, 0) - initial["counts"].get(k, 0) for k in keys
        },
        "queue_depth": current["queue_depth"],
        "shadow_inflight": current["shadow_inflight"],
        "session_counts": current["counts"],
    }


def run():
    if os.getuid() != 10001:
        raise ValueError("Unprivileged client required")
    deadline = time.monotonic() + 30
    while True:
        try:
            if request("release-router", "/health/live")["status"] == 200:
                break
        except (ValueError, OSError):
            pass
        if time.monotonic() > deadline:
            raise ValueError("Release router did not start")
        time.sleep(0.1)
    mode = os.environ["BANK_PROMOTION_MODE"]
    if mode == "shadow":
        return shadow()
    if mode == "quiesce":
        return settled()
    if mode in {"preflight", "blue_ready"}:
        result = {}
        for slot, version in [("blue", "1"), ("green", "2")]:
            if mode == "blue_ready" and slot != "blue":
                continue
            for path, wanted in [("/health/live", "alive"), ("/health/ready", "ready")]:
                value = request(slot, path)
                if (
                    value["status"] != 200
                    or HealthResponse.model_validate(value["body"]).status != wanted
                ):
                    raise ValueError("Slot health gate failed")
            result[slot] = prediction(slot, version)
        return result
    if mode == "confirm":
        expected = os.environ["BANK_PROMOTION_EXPECTED"]
        slot = {"1": "blue", "2": "green"}[expected]
        if report()["active_slot"] != slot:
            raise ValueError("Router active slot mismatch")
        result = prediction("release-router", expected)
        direct = prediction(slot, expected)
        if result["body"]["predictions"] != direct["body"]["predictions"]:
            raise ValueError("Actual router output differs from selected model")
        return result
    raise ValueError("Unsupported client operation")


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
