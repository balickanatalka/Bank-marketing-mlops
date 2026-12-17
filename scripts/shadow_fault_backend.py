"""Fault fixture for disposable stage-3 projects; never mounted into accepted slots."""

import asyncio
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.serving_contract import PredictRequest


def create_app():
    """Select a static test-only fault at startup, never through an HTTP control route."""
    app = FastAPI()
    slot, fault = os.environ["FAULT_SLOT"], os.environ["FAULT_MODE"]
    if slot not in {"blue", "green"} or fault not in {"error", "timeout", "version"}:
        raise ValueError("Unsupported fault fixture")

    @app.get("/health/ready")
    def ready():
        return {"contract_version": "v1", "status": "ready"}

    @app.post("/v1/predict")
    async def predict(body: PredictRequest, request: Request):
        rid = request.headers["X-Request-ID"]
        if fault == "timeout":
            await asyncio.sleep(2)
        if fault == "error":
            return JSONResponse(
                status_code=503,
                content={"contract_version": "v1", "request_id": rid, "error": "model_unavailable"},
                headers={"X-Request-ID": rid},
            )
        return JSONResponse(
            content={
                "contract_version": "v1",
                "request_id": rid,
                "model_name": "bank-marketing-lesson10-demo",
                "model_version": "999",
                "mode": "demonstration",
                "decision_threshold": 0.5,
                "predictions": [
                    {"class_label": "no", "probability_yes": 0.99} for _ in body.records
                ],
            },
            headers={"X-Request-ID": rid},
        )

    return app
