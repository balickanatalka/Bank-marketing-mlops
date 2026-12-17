"""BLUE/GREEN staging simulator with actual FastAPI model responses and 200 shadow pairs."""

import time
from contextlib import ExitStack

import numpy as np
from fastapi.testclient import TestClient

from scripts.promotion_data import record_hash, records
from src.lifecycle_serving import create_app
from src.serving_contract import PredictResponse, example_request


class Staging:
    """Simulate active routing locally; model slots use the real verified CT bundle loader."""

    def __init__(self, store, *, fail_green=False):
        self.store, self.fail_green = store, fail_green
        self.stack = ExitStack()
        self.clients = {}
        self.incidents = []

    def __enter__(self):
        for number, item in self.store.versions.items():
            self.clients[number] = self.stack.enter_context(
                TestClient(create_app(item["directory"], item["receipt_sha256"]))
            )
            self.ready(number)
        return self

    def __exit__(self, *args):
        return self.stack.__exit__(*args)

    def ready(self, version):
        response = self.clients[version].get("/health/ready")
        if response.status_code != 200:
            self.incidents.append(
                {
                    "event": "slot_not_ready",
                    "version": version,
                    "status": response.status_code,
                    "request_id": response.headers.get("X-Request-ID"),
                }
            )
            raise ValueError("CT slot not ready")

    def confirm(self, version):
        state = self.store.state()
        if state["phase"] == "blocked" or state["champion"] != version:
            raise ValueError("CT routing blocked or wrong version")
        if version == "2" and self.fail_green:
            self.clients["2"].app.state.loaded = None
        self.ready(version)
        response = self.clients[state["champion"]].post("/v1/predict", json=example_request())
        if response.status_code != 200:
            raise ValueError("CT active prediction failed")
        result = PredictResponse.model_validate(response.json())
        if result.model_version != version or result.request_id != response.headers["X-Request-ID"]:
            raise ValueError("CT active HTTP identity mismatch")
        return {
            "status": response.status_code,
            "version": result.model_version,
            "request_id": result.request_id,
        }

    def shadow(self, minimum):
        vectors = records()
        if len({record_hash(row) for row in vectors}) < minimum:
            raise ValueError("Insufficient unique CT shadow vectors")
        latencies = {"1": [], "2": []}
        maximum_delta = 0.0
        for row in vectors:
            replies = {}
            for number in ("1", "2"):
                started = time.perf_counter()
                response = self.clients[number].post("/v1/predict", json={"records": [row]})
                latencies[number].append(time.perf_counter() - started)
                if response.status_code != 200:
                    raise ValueError("CT shadow request failed; no skips permitted")
                parsed = PredictResponse.model_validate(response.json())
                if (
                    parsed.model_version != number
                    or parsed.request_id != response.headers["X-Request-ID"]
                ):
                    raise ValueError("CT shadow contract mismatch")
                replies[number] = parsed.predictions[0].probability_yes
            maximum_delta = max(maximum_delta, abs(replies["1"] - replies["2"]))
        return {
            "status": "PASS",
            "completed": len(vectors),
            "unique": len(vectors),
            "failed": 0,
            "skipped": 0,
            "maximum_probability_delta": maximum_delta,
            "champion_p95": float(np.quantile(latencies["1"], 0.95)),
            "challenger_p95": float(np.quantile(latencies["2"], 0.95)),
        }
