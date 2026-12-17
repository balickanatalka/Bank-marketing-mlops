"""Independent versioned RAG API; provider failures cannot change the ML prediction service."""

import json
import logging
import time

from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST
from pydantic import BaseModel, ConfigDict, Field

from src.rag.agent import DocumentationAgent, RagDependencyError
from src.rag.ingest import load_config
from src.rag.monitoring import DEPENDENCIES, RagTelemetry, dependency_status


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=3, max_length=1500)


class Citation(BaseModel):
    chunk_id: str
    source_path: str
    document_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    section: str
    quote: str


class AskResponse(BaseModel):
    schema_version: str
    answer: str
    citations: list[Citation]
    abstained: bool
    trace_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    index_version: str
    prompt_version: str
    prompt_hash: str
    embedding_version: str
    generation_version: str
    latency_seconds: float
    usage: dict
    retrieved_sources: list[str]


def create_app(agent=None, dependency_probe=None) -> FastAPI:
    """Serve public documentation only; caller roles, paths and model options are forbidden."""
    app = FastAPI(title="Bank Marketing documentation", version="1.0.0")
    service = agent or DocumentationAgent(load_config())
    telemetry = RagTelemetry()
    app.state.rag_telemetry = telemetry

    async def probe():
        try:
            state = await (
                dependency_probe() if dependency_probe else dependency_status(service.config)
            )
            state = {name: state.get(name) is True for name in DEPENDENCIES}
        except Exception:
            state = dict.fromkeys(DEPENDENCIES, False)
        telemetry.dependency_state(state)
        return state

    @app.middleware("http")
    async def observe(request, call_next):
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            telemetry.observe_http(
                request.url.path, request.method, status, time.perf_counter() - started
            )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request, _exception):
        # Preserve the documented validation-error shape, without input values or private keys.
        return JSONResponse(
            status_code=422,
            content={
                "detail": [{"loc": ["body"], "msg": "Invalid request", "type": "value_error"}]
            },
        )

    @app.get("/health/live")
    async def liveness():
        return {"status": "alive"}

    @app.get("/health/ready")
    async def readiness():
        state = await probe()
        ready = all(state.values())
        return JSONResponse(
            status_code=200 if ready else 503,
            content={"status": "ready" if ready else "not_ready", "dependencies": state},
        )

    @app.get("/metrics", include_in_schema=False)
    async def metrics():
        await probe()
        return Response(telemetry.render(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    @app.post("/api/v1/ask", response_model=AskResponse)
    async def ask(request: AskRequest):
        try:
            result = await service.ask(request.question)
            telemetry.answers.labels("abstained" if result["abstained"] else "answered").inc()
            telemetry.observe_profile(result["usage"])
            return result
        except Exception as exc:
            telemetry.answers.labels("error").inc()
            # Exception messages may contain a prompt, provider body or local path.
            record = {"event": "rag_provider_unavailable", "type": type(exc).__name__}
            if isinstance(exc, RagDependencyError):
                telemetry.observe_profile(exc.evidence.get("usage", {}))
                record.update(
                    {key: exc.evidence[key] for key in ("trace_id", "failed_stage", "error_type")}
                )
            logging.getLogger("bank_marketing.telemetry").warning(
                json.dumps(record, sort_keys=True)
            )
            raise HTTPException(503, "Knowledge service unavailable") from None

    return app
