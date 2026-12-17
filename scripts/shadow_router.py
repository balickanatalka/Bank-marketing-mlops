"""Bounded, local-only blue router with best-effort green shadow; no promotion API."""

import asyncio
import json
import logging
import os
import re
import time
from collections import Counter, deque
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from src.serving_contract import ErrorResponse, HealthResponse, PredictRequest, PredictResponse

LOGGER = logging.getLogger("bank_marketing.shadow")
BACKENDS = {"blue": "http://blue:8000", "green": "http://green:8000"}
VERSIONS = {"blue": "1", "green": "2"}
REQUEST_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


@dataclass(frozen=True)
class Settings:
    """Resource limits only; backend addresses and the active blue slot are fixed."""

    max_clients: int = 8
    shadow_workers: int = 2
    shadow_queue: int = 8
    max_body_bytes: int = 65536
    max_response_bytes: int = 65536
    body_timeout: float = 2.0
    blue_timeout: float = 2.0
    green_timeout: float = 0.5
    report_history: int = 64

    def __post_init__(self):
        for name in ("max_clients", "shadow_workers", "shadow_queue", "report_history"):
            value = getattr(self, name)
            if type(value) is not int or not 1 <= value <= 128:
                raise ValueError("Invalid bounded concurrency/history setting")
        for name in ("max_body_bytes", "max_response_bytes"):
            value = getattr(self, name)
            if type(value) is not int or not 1024 <= value <= 1048576:
                raise ValueError("Invalid byte limit")
        for name in ("body_timeout", "blue_timeout", "green_timeout"):
            value = getattr(self, name)
            if type(value) not in (int, float) or not 0.01 <= value <= 10:
                raise ValueError("Invalid timeout")


class BackendError(Exception):
    """Expose only stable error codes, never backend bodies or exception text."""

    def __init__(self, status: int, code: str, kind: str):
        self.status, self.code, self.kind = status, code, kind


def error(status: int, code: str, request_id: str) -> JSONResponse:
    """Use the existing v1 error envelope for bounded-router errors too."""
    return JSONResponse(
        status_code=status,
        content=ErrorResponse(
            contract_version="v1", request_id=request_id, error=code
        ).model_dump(),
        headers={"X-Request-ID": request_id},
    )


class Engine:
    """Own a fixed worker pool, bounded queue and input-free comparison summaries."""

    def __init__(self, settings: Settings, transport=None, routing=None):
        self.settings = settings
        self.transport = transport
        self.routing = routing
        self.queue = asyncio.Queue(maxsize=settings.shadow_queue)
        self.counts = Counter()
        self.history = deque(maxlen=settings.report_history)
        self.latencies = {slot: {"count": 0, "total_ms": 0.0, "max_ms": 0.0} for slot in BACKENDS}
        self.clients = 0
        self.inflight = 0
        self.tasks = []

    def active(self):
        """Capture one allowed slot per request; an unreadable release state fails closed."""
        try:
            slot = self.routing() if self.routing is not None else "blue"
            if slot not in BACKENDS:
                raise ValueError("Invalid active slot")
            return slot
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise BackendError(503, "model_unavailable", "routing_blocked") from exc

    async def open(self):
        """Create only the fixed shadow workers; each admitted call owns one socket."""
        self.tasks = [
            asyncio.create_task(self.worker()) for _ in range(self.settings.shadow_workers)
        ]

    async def close(self):
        """Cancel bounded workers and close their sockets on shutdown."""
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    async def exchange(self, slot, path, request_id, body):
        """Speak only the known API's length-framed JSON HTTP/1.x, never a general proxy."""
        reader, writer = await asyncio.open_connection(slot, 8000, limit=8192)
        try:
            content = json.dumps(body, separators=(",", ":")).encode() if body is not None else b""
            method = "POST" if body is not None else "GET"
            headers = (
                f"{method} {path} HTTP/1.1\r\nHost: {slot}:8000\r\n"
                f"X-Request-ID: {request_id}\r\nContent-Type: application/json\r\n"
                f"Content-Length: {len(content)}\r\nConnection: close\r\n\r\n"
            )
            writer.write(headers.encode("ascii") + content)
            await writer.drain()
            raw = await reader.readuntil(b"\r\n\r\n")
            lines = raw.decode("ascii").split("\r\n")
            protocol, status, _ = lines[0].split(" ", 2)
            if protocol not in {"HTTP/1.0", "HTTP/1.1"}:
                raise ValueError("Unexpected HTTP protocol")
            response_headers = {}
            for line in lines[1:]:
                if not line:
                    continue
                key, value = line.split(":", 1)
                key = key.lower()
                if key in response_headers:
                    raise ValueError("Duplicate HTTP header")
                response_headers[key] = value.strip()
            if (
                "transfer-encoding" in response_headers
                or response_headers.get("content-type", "").split(";")[0] != "application/json"
            ):
                raise ValueError("Unexpected response framing/type")
            length = int(response_headers["content-length"])
            if not 0 <= length <= self.settings.max_response_bytes:
                raise BackendError(502, "prediction_failed", "oversized_response")
            return int(status), response_headers, await reader.readexactly(length)
        except (
            KeyError,
            UnicodeError,
            asyncio.IncompleteReadError,
            asyncio.LimitOverrunError,
        ) as exc:
            raise ValueError("Invalid bounded HTTP response") from exc
        finally:
            writer.close()

    def event(self, **fields):
        """Only callers' explicit scalar summaries enter logs/history, never request bodies."""
        self.history.append(fields)
        LOGGER.info(json.dumps(fields, sort_keys=True))

    async def call(self, slot: str, path: str, request_id: str, body: dict | None = None):
        """Call a fixed backend without redirects/proxies/retries; cap total time and bytes."""
        if slot not in BACKENDS or path not in {"/v1/predict", "/health/ready"}:
            raise ValueError("Backend target is not allowed")
        timeout = self.settings.blue_timeout if slot == "blue" else self.settings.green_timeout
        started = time.perf_counter()
        try:
            async with asyncio.timeout(timeout):
                exchange = self.transport or self.exchange
                status, headers, content = await exchange(slot, path, request_id, body)
                if len(content) > self.settings.max_response_bytes:
                    raise BackendError(502, "prediction_failed", "oversized_response")
                if status != 200:
                    if status in {422, 500, 503}:
                        parsed = ErrorResponse.model_validate_json(content)
                        raise BackendError(status, parsed.error, "backend_error")
                    raise BackendError(502, "prediction_failed", "unexpected_status")
                if body is None:
                    if HealthResponse.model_validate_json(content).status != "ready":
                        raise ValueError("Incorrect readiness")
                    return None
                result = PredictResponse.model_validate_json(content)
                if (
                    result.model_version != VERSIONS[slot]
                    or result.model_name != "bank-marketing-lesson10-demo"
                    or len(result.predictions) != len(body["records"])
                    or headers.get("x-request-id") != result.request_id
                ):
                    raise BackendError(502, "prediction_failed", "model_identity_or_contract")
                return result
        except TimeoutError as exc:
            raise BackendError(504, "prediction_failed", "timeout") from exc
        except OSError as exc:
            raise BackendError(503, "model_unavailable", "unavailable") from exc
        except ValueError as exc:
            raise BackendError(502, "prediction_failed", "invalid_contract") from exc
        finally:
            elapsed = (time.perf_counter() - started) * 1000
            summary = self.latencies[slot]
            summary["count"] += 1
            summary["total_ms"] += elapsed
            summary["max_ms"] = max(summary["max_ms"], elapsed)

    def enqueue(self, request_id: str, body: dict, blue: PredictResponse):
        """Never wait for queue space and never create a task per request."""
        try:
            self.queue.put_nowait((request_id, body, blue))
            self.counts["shadow_enqueued"] += 1
        except asyncio.QueueFull:
            self.counts["shadow_skipped_full"] += 1
            self.event(event="shadow_skipped", request_id=request_id, reason="queue_full")

    async def worker(self):
        """Shadow failures produce evidence only; no path can change a blue response."""
        while True:
            request_id, body, blue = await self.queue.get()
            self.inflight += 1
            try:
                green = await self.call("green", "/v1/predict", request_id, body)
                deltas = [
                    abs(b.probability_yes - g.probability_yes)
                    for b, g in zip(blue.predictions, green.predictions, strict=True)
                ]
                agreements = sum(
                    b.class_label == g.class_label
                    for b, g in zip(blue.predictions, green.predictions, strict=True)
                )
                self.counts["shadow_completed"] += 1
                self.event(
                    event="shadow_comparison",
                    request_id=request_id,
                    blue_version=blue.model_version,
                    green_version=green.model_version,
                    records=len(deltas),
                    class_agreements=agreements,
                    mean_probability_delta=sum(deltas) / len(deltas),
                    max_probability_delta=max(deltas),
                )
            except BackendError as exc:
                self.counts["shadow_failed"] += 1
                self.counts["shadow_" + exc.kind] += 1
                self.event(
                    event="shadow_error", request_id=request_id, kind=exc.kind, status=exc.status
                )
            finally:
                self.inflight -= 1
                self.queue.task_done()

    def report(self):
        """Read-only, bounded demo evidence; not a control or promotion endpoint."""
        try:
            active = self.active()
        except BackendError:
            active = "blocked"
        return {
            "active_slot": active,
            "versions": VERSIONS,
            "limits": asdict(self.settings),
            "counts": dict(self.counts),
            "queue_depth": self.queue.qsize(),
            "shadow_inflight": self.inflight,
            "active_clients": self.clients,
            "worker_count": len(self.tasks),
            "workers_alive": sum(not t.done() for t in self.tasks),
            "latency_ms": {
                slot: {
                    **values,
                    "mean_ms": values["total_ms"] / values["count"] if values["count"] else 0,
                }
                for slot, values in self.latencies.items()
            },
            "recent_events": list(self.history),
        }


class Admission:
    """Bound actual ASGI bytes and admitted requests before validation allocates a batch."""

    def __init__(self, app, engine: Engine):
        self.app, self.engine = app, engine

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        candidate = headers.get(b"x-request-id", b"").decode("ascii", errors="ignore")
        request_id = candidate if REQUEST_ID.fullmatch(candidate) else str(uuid4())
        scope.setdefault("state", {})["request_id"] = request_id
        if scope["path"] != "/v1/predict" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        engine = self.engine
        if engine.clients >= engine.settings.max_clients:
            engine.counts["client_overloaded"] += 1
            return await error(429, "prediction_failed", request_id)(scope, receive, send)
        engine.clients += 1
        try:
            body = bytearray()
            try:
                async with asyncio.timeout(engine.settings.body_timeout):
                    while True:
                        message = await receive()
                        if message["type"] == "http.disconnect":
                            return
                        chunk = message.get("body", b"")
                        if len(body) + len(chunk) > engine.settings.max_body_bytes:
                            engine.counts["client_oversized"] += 1
                            return await error(413, "invalid_request", request_id)(
                                scope, receive, send
                            )
                        body.extend(chunk)
                        if not message.get("more_body", False):
                            break
            except TimeoutError:
                engine.counts["client_body_timeout"] += 1
                return await error(408, "invalid_request", request_id)(scope, receive, send)
            delivered = False

            async def replay():
                nonlocal delivered
                if not delivered:
                    delivered = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}
                return await receive()

            return await self.app(scope, replay, send)
        finally:
            engine.clients -= 1


def create_app(settings: Settings | None = None, transport=None, routing=None) -> FastAPI:
    """Create a fixed-blue demo router; transport injection is available only to tests."""
    if settings is None:
        path = os.environ.get("BANK_SHADOW_SETTINGS")
        settings = Settings(**json.loads(Path(path).read_text())) if path else Settings()
    engine = Engine(settings, transport, routing)

    @asynccontextmanager
    async def lifespan(app):
        await engine.open()
        try:
            yield
        finally:
            await engine.close()

    app = FastAPI(title="Bank Marketing blue/shadow demo", version="v1", lifespan=lifespan)
    app.state.engine = engine
    app.add_middleware(Admission, engine=engine)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        engine.counts["client_invalid"] += 1
        return error(422, "invalid_request", request.state.request_id)

    @app.get("/health/live", response_model=HealthResponse)
    async def live():
        return HealthResponse(contract_version="v1", status="alive")

    @app.get("/health/ready", response_model=HealthResponse)
    async def ready(request: Request):
        try:
            await engine.call(engine.active(), "/health/ready", request.state.request_id)
        except BackendError:
            return error(503, "model_unavailable", request.state.request_id)
        return HealthResponse(contract_version="v1", status="ready")

    @app.get("/demo/shadow-report")
    async def report():
        return engine.report()

    @app.post("/v1/predict", response_model=PredictResponse)
    async def predict(body: PredictRequest, request: Request):
        request_id = request.state.request_id
        engine.counts["client_received"] += 1
        try:
            if request.url.query:
                raise ValueError("Query parameters are not accepted")
            body = body.model_dump()
        except ValueError:
            engine.counts["client_invalid"] += 1
            return error(422, "invalid_request", request_id)
        active = "routing"
        try:
            active = engine.active()
            result = await engine.call(active, "/v1/predict", request_id, body)
        except BackendError as exc:
            engine.counts[active + "_failed"] += 1
            engine.counts["shadow_skipped_" + active + "_failure"] += 1
            engine.event(
                event=active + "_error", request_id=request_id, status=exc.status, kind=exc.kind
            )
            return error(exc.status, exc.code, request_id)
        engine.counts[active + "_completed"] += 1
        if active == "blue":
            engine.enqueue(request_id, body, result)
        # The backend has its own ID; the router owns client correlation for both copies.
        result = result.model_copy(update={"request_id": request_id})
        return JSONResponse(result.model_dump(), headers={"X-Request-ID": request_id})

    return app
