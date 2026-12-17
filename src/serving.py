"""Local demonstration API over an integrity-checked lesson-7 model package."""

import json
import logging
import os
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from opentelemetry.trace import Status, StatusCode
from prometheus_client import CONTENT_TYPE_LATEST
from sklearn.pipeline import Pipeline
from starlette.responses import Response

from src.observability import Observability, WindowCollector
from src.registry import LocalRegistry, input_schema, validate_input
from src.serving_bundle import load_bundle
from src.serving_contract import (
    API_TO_MODEL,
    ErrorResponse,
    HealthResponse,
    ModelInfoResponse,
    Prediction,
    PredictRequest,
    PredictResponse,
)

LOGGER = logging.getLogger("bank_marketing.serving")


@dataclass(frozen=True)
class ServingSettings:
    """Use registry evidence plus selector, or a bundle plus external receipt hash."""

    evidence: Path | None = None
    version: str | None = None
    alias: str | None = None
    bundle: Path | None = None
    receipt_sha256: str | None = None

    @classmethod
    def from_environment(cls):
        """Read configuration at startup; a fresh clone has no default registry."""
        evidence = os.environ.get("BANK_MARKETING_SERVING_EVIDENCE")
        bundle = os.environ.get("BANK_MARKETING_SERVING_BUNDLE")
        if bool(evidence) == bool(bundle):
            raise ValueError("Choose explicit registry evidence or a portable bundle")
        return cls(
            Path(evidence) if evidence else None,
            os.environ.get("BANK_MARKETING_SERVING_VERSION"),
            os.environ.get("BANK_MARKETING_SERVING_ALIAS"),
            Path(bundle) if bundle else None,
            os.environ.get("BANK_MARKETING_SERVING_RECEIPT_SHA256"),
        )


@dataclass(frozen=True)
class LoadedModel:
    """Keep the verified complete pipeline in memory; never reload per request."""

    model: Pipeline
    name: str
    version: str
    threshold: float
    schema: dict
    lineage: dict = field(default_factory=dict)


def load_model(settings: ServingSettings) -> LoadedModel:
    """Reuse lesson-7 integrity, lineage and quality gates without alias writes."""
    if settings.bundle is not None:
        if any(
            value is not None for value in (settings.evidence, settings.version, settings.alias)
        ):
            raise ValueError("Bundle and registry selectors are mutually exclusive")
        model, metadata, receipt = load_bundle(settings.bundle, settings.receipt_sha256)
        return checked_model(model, metadata, receipt["model_name"], receipt["model_version"])
    if settings.evidence is None or settings.receipt_sha256 is not None:
        raise ValueError("Explicit registry evidence is required")
    if (settings.version is None) == (settings.alias is None):
        raise ValueError("Choose exactly one model selector")
    if settings.alias is not None and settings.alias != "challenger":
        raise ValueError("Only the demonstration challenger alias is supported")
    if settings.version is not None and (
        not settings.version.isdecimal() or int(settings.version) < 1
    ):
        raise ValueError("Model version must be positive")
    store = LocalRegistry.from_evidence(settings.evidence)
    version = settings.version or store.resolve(settings.alias)
    metadata = store.metadata(version)
    store.check(version)
    model = store.load(version)
    return checked_model(model, metadata, store.name, version)


def checked_model(model: Pipeline, metadata: dict, name: str, version: str) -> LoadedModel:
    """Apply the same v1 feature and binary-output checks to either package source."""
    expected = input_schema(list(API_TO_MODEL.values()))
    if list(metadata["schema"].items()) != list(expected.items()):
        raise ValueError("Model does not implement the v1 feature contract")
    if not isinstance(model, Pipeline) or list(model.classes_) != [0, 1]:
        raise ValueError("A complete binary pipeline is required")
    lineage = {
        key: metadata.get(key)
        for key in (
            "git_sha",
            "source_run_id",
            "raw_sha256",
            "data_config_sha256",
            "protocol_sha256",
            "uv_lock_sha256",
        )
    }
    return LoadedModel(
        model, name, version, metadata["parameters"]["decision_threshold"], expected, lineage
    )


def score(loaded: LoadedModel, request: PredictRequest) -> list[Prediction]:
    """Map the API contract, then call the unchanged fitted preprocessing pipeline."""
    frame = pd.DataFrame.from_records(
        [
            {model: getattr(record, api) for api, model in API_TO_MODEL.items()}
            for record in request.records
        ],
        columns=list(API_TO_MODEL.values()),
    )
    validate_input(frame, loaded.schema)
    probabilities = np.asarray(loaded.model.predict_proba(frame))
    if (
        probabilities.shape != (len(frame), 2)
        or not np.isfinite(probabilities).all()
        or (probabilities < 0).any()
        or (probabilities > 1).any()
        or not np.allclose(probabilities.sum(axis=1), 1)
    ):
        raise ValueError("Invalid model output")
    return [
        Prediction(probability_yes=float(p), class_label="yes" if p >= loaded.threshold else "no")
        for p in probabilities[:, 1]
    ]


def create_app(
    settings: ServingSettings | None = None,
    *,
    telemetry: Observability | None = None,
    model_loader=None,
) -> FastAPI:
    """Build a local demo service; startup failure keeps liveness but disables readiness."""

    telemetry = telemetry or Observability()
    if settings is not None and model_loader is not None:
        raise ValueError("Use either serving settings or an explicit verified model loader")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.loaded = None
        try:
            with telemetry.span("model.load"):
                app.state.loaded = (
                    model_loader()
                    if model_loader is not None
                    else load_model(settings or ServingSettings.from_environment())
                )
        except Exception:
            LOGGER.error(json.dumps({"event": "model_load_failed"}))
        yield
        app.state.loaded = None
        telemetry.provider.shutdown()

    app = FastAPI(title="Bank Marketing demonstration API", version="v1", lifespan=lifespan)
    app.state.loaded = None
    app.state.telemetry = telemetry
    report_path = os.environ.get("BANK_MARKETING_MONITORING_REPORT")
    if report_path:
        telemetry.registry.register(
            WindowCollector(
                report_path,
                lambda: (
                    (app.state.loaded.name, app.state.loaded.version)
                    if app.state.loaded
                    else (None, None)
                ),
            )
        )

    def error(request: Request, status: int, code: str):
        return JSONResponse(
            status_code=status,
            content=ErrorResponse(
                contract_version="v1",
                request_id=request.state.request_id,
                error=code,
            ).model_dump(),
        )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request.state.request_id = str(uuid4())
        started = time.perf_counter()
        route = (
            request.url.path
            if request.url.path
            in {
                "/v1/predict",
                "/api/v1/predict",
                "/health/live",
                "/health/ready",
                "/health",
                "/ready",
                "/model-info",
                "/metrics",
            }
            else "other"
        )
        with telemetry.span(
            "http.request", request_id=request.state.request_id, route=route
        ) as span:
            request.state.trace_id = f"{span.get_span_context().trace_id:032x}"
            try:
                response = await call_next(request)
            except Exception:
                response = error(request, 500, "prediction_failed")
            span.set_attribute("http_status", response.status_code)
            if response.status_code >= 500:
                span.set_status(Status(StatusCode.ERROR))
        duration = time.perf_counter() - started
        if route != "/metrics":
            telemetry.observe(request.url.path, request.method, response.status_code, duration)
        response.headers["X-Request-ID"] = request.state.request_id
        loaded = app.state.loaded
        LOGGER.info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": request.state.request_id,
                    "trace_id": request.state.trace_id,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                    "model_version": loaded.version if loaded else None,
                    "model_name": loaded.name if loaded else None,
                    "records": getattr(request.state, "record_count", None),
                }
            )
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        if request.url.path in {"/v1/predict", "/api/v1/predict"}:
            telemetry.invalid(exc.errors())
        return error(request, 422, "invalid_request")

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(telemetry.render(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    @app.get("/health", response_model=HealthResponse)
    @app.get("/health/live", response_model=HealthResponse)
    def live():
        return HealthResponse(contract_version="v1", status="alive")

    @app.get("/ready", response_model=HealthResponse, responses={503: {"model": ErrorResponse}})
    @app.get(
        "/health/ready", response_model=HealthResponse, responses={503: {"model": ErrorResponse}}
    )
    def ready(request: Request):
        if app.state.loaded is None:
            return error(request, 503, "model_unavailable")
        return HealthResponse(contract_version="v1", status="ready")

    @app.get(
        "/model-info", response_model=ModelInfoResponse, responses={503: {"model": ErrorResponse}}
    )
    def model_info(request: Request):
        loaded = app.state.loaded
        if loaded is None:
            return error(request, 503, "model_unavailable")
        return ModelInfoResponse(
            contract_version="v1",
            model_name=loaded.name,
            model_version=loaded.version,
            decision_threshold=loaded.threshold,
            lineage=loaded.lineage,
        )

    @app.post(
        "/api/v1/predict",
        response_model=PredictResponse,
        responses={
            422: {"model": ErrorResponse},
            503: {"model": ErrorResponse},
            500: {"model": ErrorResponse},
        },
    )
    @app.post(
        "/v1/predict",
        response_model=PredictResponse,
        responses={
            422: {"model": ErrorResponse},
            503: {"model": ErrorResponse},
            500: {"model": ErrorResponse},
        },
    )
    def predict(body: PredictRequest, request: Request):
        request.state.record_count = len(body.records)
        telemetry.input(body)
        with telemetry.span("model.select", request_id=request.state.request_id) as span:
            loaded = app.state.loaded
            if loaded:
                span.set_attribute("model_version", loaded.version)
        if loaded is None:
            return error(request, 503, "model_unavailable")
        try:
            with telemetry.span(
                "model.predict", request_id=request.state.request_id, model_version=loaded.version
            ) as span:
                try:
                    predictions = score(loaded, body)
                except Exception:
                    span.set_status(Status(StatusCode.ERROR))
                    raise
        except Exception:
            return error(request, 500, "prediction_failed")
        return PredictResponse(
            contract_version="v1",
            mode="demonstration",
            request_id=request.state.request_id,
            model_name=loaded.name,
            model_version=loaded.version,
            decision_threshold=loaded.threshold,
            predictions=predictions,
        )

    return app
