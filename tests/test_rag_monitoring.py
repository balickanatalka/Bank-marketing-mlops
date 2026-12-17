"""RAG request outcomes, dependency readiness and telemetry privacy without live services."""

import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from src.rag.api import create_app
from src.rag.ingest import load_config
from src.rag.monitoring import DEPENDENCIES, dependency_status


class AgentStub:
    config = load_config()

    async def ask(self, question):
        if question == "outage":
            raise ConnectionError("PROVIDER_PRIVATE_CANARY")
        abstained = question == "no evidence"
        return {
            "schema_version": "v1",
            "answer": "No evidence" if abstained else "Documented fact.",
            "citations": [],
            "abstained": abstained,
            "trace_id": "a" * 32,
            "index_version": "b" * 64,
            "prompt_version": "test",
            "prompt_hash": "c" * 64,
            "embedding_version": "d" * 64,
            "generation_version": "e" * 64,
            "latency_seconds": 1.0,
            "usage": {"timings_seconds": {"embedding": 0.2}},
            "retrieved_sources": [],
        }


async def available():
    return dict.fromkeys(DEPENDENCIES, True)


def test_metrics_observe_answers_refusals_validation_errors_and_dependency_errors_without_payloads(
    caplog,
):
    with TestClient(create_app(AgentStub(), available)) as client:
        for question, status in [
            ("QUESTION_PRIVATE_CANARY", 200),
            ("no evidence", 200),
            ("outage", 503),
        ]:
            assert client.post("/api/v1/ask", json={"question": question}).status_code == status
        invalid = client.post("/api/v1/ask", json={"question": "SECRET_INPUT_CANARY" * 100})
        assert invalid.status_code == 422 and "SECRET_INPUT_CANARY" not in invalid.text
        client.get("/PRIVATE_PATH_CANARY")
        metrics = client.get("/metrics").text
        assert 'bank_rag_answers_total{outcome="answered"} 1.0' in metrics
        assert 'bank_rag_answers_total{outcome="abstained"} 1.0' in metrics
        assert 'bank_rag_answers_total{outcome="error"} 1.0' in metrics
        assert 'status="422"' in metrics and 'status="503"' in metrics
        assert 'stage="embedding"' in metrics and 'le="30.0"' in metrics
        assert 'dependency="qdrant"} 1.0' in metrics
        for canary in [
            "QUESTION_PRIVATE_CANARY",
            "PROVIDER_PRIVATE_CANARY",
            "SECRET_INPUT_CANARY",
            "PRIVATE_PATH_CANARY",
        ]:
            assert canary not in metrics and canary not in caplog.text
        assert "trace_id" not in metrics and "source_path" not in metrics


def test_registries_are_per_app_and_liveness_does_not_claim_readiness():
    async def missing():
        return {"qdrant": True, "ollama": True, "index": False, "models": True}

    one, two = create_app(AgentStub(), missing), create_app(AgentStub(), available)
    with TestClient(one) as first, TestClient(two) as second:
        assert first.get("/health/live").status_code == 200
        assert first.get("/health/ready").status_code == 503
        assert second.get("/health/ready").status_code == 200
        first.post("/api/v1/ask", json={"question": "documented fact"})
        assert 'outcome="answered"} 0.0' in second.get("/metrics").text


@pytest.mark.parametrize("correct_digest", [True, False])
@pytest.mark.parametrize(
    "index_state",
    [
        {"status": "green", "points_count": 63},
        {"status": "red", "points_count": 63},
        {"status": "green", "points_count": 0},
        {"status": "green", "points_count": True},
        {"status": "green", "points_count": 32},
    ],
)
def test_readiness_checks_pinned_models_and_index_without_generation(
    monkeypatch, correct_digest, index_state
):
    from src.rag import monitoring

    config = load_config()
    original = httpx.AsyncClient
    paths = []

    def handle(request):
        paths.append(request.url.path)
        if request.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": config[f"{role}_model"],
                            "digest": config[f"{role}_digest"] if correct_digest else "wrong",
                        }
                        for role in ["embedding", "generation"]
                    ]
                },
            )
        if request.url.path.endswith("/points/count"):
            return httpx.Response(200, json={"result": {"count": index_state["points_count"]}})
        return httpx.Response(200, json={"result": index_state})

    monkeypatch.setattr(monitoring, "snapshot", lambda cfg: ("version", [None] * 63))
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs),
    )
    state = asyncio.run(dependency_status(config))
    assert state["qdrant"] and state["ollama"]
    assert state["index"] is (index_state == {"status": "green", "points_count": 63})
    assert state["models"] is correct_digest
    assert set(paths) == {
        "/healthz",
        "/api/tags",
        "/collections/bank_rag_version",
        "/collections/bank_rag_version/points/count",
    }
