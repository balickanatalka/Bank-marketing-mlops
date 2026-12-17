"""Internal synthetic HTTP client; targets only router/blue/green on the demo network."""

import json
import os
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from src.serving_contract import ErrorResponse, PredictResponse, example_request


def request(path, body=None, *, host="router", request_id=None):
    """Do not accept an arbitrary URL, proxy, redirect or externally supplied payload."""
    if host not in {"router", "blue", "green"} or path not in {
        "/health/live",
        "/health/ready",
        "/v1/predict",
        "/demo/shadow-report",
        "/v1/predict?backend=http://external.example",
    }:
        raise ValueError("Disallowed probe target")
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    rid = request_id or str(uuid4())
    req = urllib.request.Request(
        f"http://{host}:8000{path}",
        data=data,
        headers={"Content-Type": "application/json", "X-Request-ID": rid},
    )
    started = time.perf_counter()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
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


def settled_report():
    """Wait only in the test client, never in the request/response path."""
    deadline = time.monotonic() + 8
    while True:
        report = request("/demo/shadow-report")["body"]
        if report["queue_depth"] == report["shadow_inflight"] == 0:
            return report
        if time.monotonic() > deadline:
            raise AssertionError("Shadow did not settle within the bounded test interval")
        time.sleep(0.02)


def run(case):
    """Measure real router responses and fault outcomes without logging any input records."""
    if os.getuid() != 10001:
        raise ValueError("Unprivileged probe required")
    deadline = time.monotonic() + 30
    while True:
        try:
            if request("/health/live")["status"] == 200:
                break
        except (OSError, ValueError):
            pass
        if time.monotonic() > deadline:
            raise AssertionError("Router not live")
        time.sleep(0.1)
    for slot in ("blue", "green"):
        if case == slot + "_unavailable":
            continue
        while True:
            try:
                if request("/health/ready", host=slot)["status"] == 200:
                    break
            except (OSError, ValueError):
                pass
            if time.monotonic() > deadline:
                raise AssertionError("Required test backend not ready")
            time.sleep(0.1)
    results = []
    if case in {"shadow_overload", "blue_overload"}:
        with ThreadPoolExecutor(max_workers=16) as pool:
            results = list(pool.map(lambda _: request("/v1/predict", example_request()), range(16)))
    else:
        count = 6 if case == "positive" else 1
        for _ in range(count):
            rid = "synthetic-" + uuid4().hex
            result = request("/v1/predict", example_request(), request_id=rid)
            assert result["request_id"] == result["body"]["request_id"] == rid
            results.append(result)
    statuses = Counter(r["status"] for r in results)
    report = settled_report()
    if case.startswith("green_") or case in {"positive", "shadow_overload"}:
        assert set(statuses) == {200}, statuses
        for result in results:
            assert PredictResponse.model_validate(result["body"]).model_version == "1"
        if case.startswith("green_"):
            assert report["counts"].get("shadow_failed", 0) >= 1, report
        elif case == "shadow_overload":
            assert report["counts"].get("shadow_skipped_full", 0) >= 1, report
        else:
            assert report["counts"]["shadow_completed"] == 6
            assert report["counts"].get("shadow_failed", 0) == 0
            assert all(e["green_version"] == "2" for e in report["recent_events"])
    else:
        expected = {"blue_unavailable": 503, "blue_version": 502, "blue_timeout": 504}
        if case == "blue_overload":
            assert statuses[429] > 0 and statuses[504] > 0, statuses
        else:
            assert set(statuses) == {expected[case]}, statuses
        assert report["counts"].get("shadow_enqueued", 0) == 0
        for result in results:
            ErrorResponse.model_validate(result["body"])
    validation = {}
    if case == "positive":
        for label, path, body, status in [
            ("invalid", "/v1/predict", {"records": []}, 422),
            ("oversized", "/v1/predict", b"x" * 65537, 413),
            ("proxy_query", "/v1/predict?backend=http://external.example", example_request(), 422),
        ]:
            item = request(path, body)
            assert item["status"] == status
            ErrorResponse.model_validate(item["body"])
            validation[label] = item["status"]
        blue = request("/v1/predict", example_request(), host="blue")
        green = request("/v1/predict", example_request(), host="green")
        assert blue["body"]["predictions"] == results[0]["body"]["predictions"]
        assert blue["body"]["predictions"] != green["body"]["predictions"]
        validation["direct_versions"] = [
            blue["body"]["model_version"],
            green["body"]["model_version"],
        ]
        validation["direct_predictions"] = {
            s: r["body"]["predictions"] for s, r in [("blue", blue), ("green", green)]
        }
    assert report["worker_count"] == report["workers_alive"] == report["limits"]["shadow_workers"]
    return {
        "status": "PASS",
        "case": case,
        "http_status_counts": dict(statuses),
        "client_elapsed_ms": [r["elapsed_ms"] for r in results],
        "responses": [r["body"] for r in results],
        "report": report,
        "validation": validation,
    }


if __name__ == "__main__":
    print(json.dumps(run(os.environ["BANK_SHADOW_CASE"]), sort_keys=True))
