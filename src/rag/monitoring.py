"""Per-app, bounded Prometheus telemetry and lightweight local dependency readiness."""

import asyncio
import math

import httpx
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest

from src.rag.ingest import snapshot
from src.rag.profiling import STAGES

DEPENDENCIES = ("qdrant", "ollama", "index", "models")
ROUTES = {"/api/v1/ask", "/metrics", "/health/live", "/health/ready"}
BUCKETS = (0.05, 0.1, 0.5, 1, 2.5, 5, 10, 15, 20, 30, 45, 60, 90, 120, 180)


class RagTelemetry:
    """Never label or export question text, source hashes, user IDs or trace IDs."""

    def __init__(self):
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "bank_rag_http_requests_total",
            "RAG HTTP requests",
            ["route", "method", "status"],
            registry=self.registry,
        )
        self.duration = Histogram(
            "bank_rag_request_duration_seconds",
            "RAG HTTP duration",
            ["route"],
            buckets=BUCKETS,
            registry=self.registry,
        )
        self.answers = Counter(
            "bank_rag_answers_total",
            "Valid ask outcomes",
            ["outcome"],
            registry=self.registry,
        )
        self.stages = Histogram(
            "bank_rag_stage_duration_seconds",
            "Inclusive internal stage duration",
            ["stage"],
            buckets=BUCKETS,
            registry=self.registry,
        )
        self.dependencies = Gauge(
            "bank_rag_dependency_up",
            "Latest lightweight dependency readiness",
            ["dependency"],
            registry=self.registry,
        )
        for outcome in ("answered", "abstained", "error"):
            self.answers.labels(outcome).inc(0)

    def observe_http(self, path, method, status, seconds):
        route = path if path in ROUTES else "unmatched"
        method = method if method in {"GET", "POST"} else "OTHER"
        self.requests.labels(route, method, str(status)).inc()
        self.duration.labels(route).observe(seconds)

    def observe_profile(self, usage):
        for stage, seconds in usage.get("timings_seconds", {}).items():
            if (
                stage in STAGES
                and type(seconds) in (float, int)
                and math.isfinite(seconds)
                and seconds >= 0
            ):
                self.stages.labels(stage).observe(seconds)

    def dependency_state(self, state):
        for name in DEPENDENCIES:
            self.dependencies.labels(name).set(state.get(name) is True)

    def render(self):
        return generate_latest(self.registry)


async def dependency_status(config):
    """Check readiness without inference, embedding, source contents or exception messages."""
    result = dict.fromkeys(DEPENDENCIES, False)
    try:
        version, chunks = snapshot(config)
    except Exception:
        return result
    async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
        responses = await asyncio.gather(
            client.get(config["qdrant_url"] + "/healthz"),
            client.get(config["qdrant_url"] + "/collections/bank_rag_" + version),
            client.get(config["ollama_url"] + "/api/tags"),
            client.post(
                config["qdrant_url"] + "/collections/bank_rag_" + version + "/points/count",
                json={"exact": True},
            ),
            return_exceptions=True,
        )
    qdrant, index, ollama, count_response = responses
    result["qdrant"] = isinstance(qdrant, httpx.Response) and qdrant.status_code == 200
    if isinstance(index, httpx.Response) and index.status_code == 200:
        try:
            collection = index.json()["result"]
            result["index"] = (
                collection["status"] == "green"
                and type(collection["points_count"]) is int
                and collection["points_count"] > 0
                and isinstance(count_response, httpx.Response)
                and count_response.status_code == 200
                and type(count_response.json()["result"]["count"]) is int
                and count_response.json()["result"]["count"] == len(chunks)
            )
        except (ValueError, KeyError, TypeError):
            pass
    result["ollama"] = isinstance(ollama, httpx.Response) and ollama.status_code == 200
    if result["ollama"]:
        try:
            available = {m["name"]: m["digest"] for m in ollama.json()["models"]}
            result["models"] = all(
                available.get(config[f"{role}_model"]) == config[f"{role}_digest"]
                for role in ("embedding", "generation")
            )
        except (ValueError, KeyError, TypeError):
            pass
    return result
