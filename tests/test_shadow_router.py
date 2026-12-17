"""Behavioral tests for bounded shadow routing without Docker or real datasets."""

import asyncio
import json

import httpx
import pytest

from scripts.shadow_router import BackendError, Engine, Settings, create_app
from src.serving_contract import PredictResponse, example_request


def adapter(backend):
    async def exchange(slot, path, request_id, body):
        request = httpx.Request(
            "POST", f"http://{slot}:8000{path}", json=body, headers={"X-Request-ID": request_id}
        )
        try:
            response = await backend(request)
        except httpx.TimeoutException as exc:
            raise TimeoutError from exc
        except httpx.RequestError as exc:
            raise OSError from exc
        return response.status_code, dict(response.headers), response.content

    return exchange


def payload(slot, request_id, body):
    return {
        "contract_version": "v1",
        "request_id": request_id,
        "model_name": "bank-marketing-lesson10-demo",
        "model_version": "1" if slot == "blue" else "2",
        "mode": "demonstration",
        "decision_threshold": 0.5,
        "predictions": [
            {"class_label": "no", "probability_yes": 0.1 if slot == "blue" else 0.2}
            for _ in body["records"]
        ],
    }


async def drain(app):
    await asyncio.wait_for(app.state.engine.queue.join(), 2)


def test_blue_response_and_request_id_survive_blocked_green_with_same_input():
    async def scenario():
        release = asyncio.Event()
        captured = {}

        async def backend(request):
            slot = request.url.host
            body = json.loads(request.content)
            captured[slot] = body
            if slot == "green":
                await release.wait()
            rid = request.headers["X-Request-ID"]
            return httpx.Response(200, json=payload(slot, rid, body), headers={"X-Request-ID": rid})

        app = create_app(Settings(green_timeout=1), adapter(backend))
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://router"
            ) as c:
                response = await asyncio.wait_for(
                    c.post(
                        "/v1/predict",
                        json=example_request(),
                        headers={"X-Request-ID": "synthetic-001"},
                    ),
                    0.3,
                )
                assert response.status_code == 200
                assert (
                    response.headers["X-Request-ID"]
                    == response.json()["request_id"]
                    == "synthetic-001"
                )
                assert PredictResponse.model_validate(response.json()).model_version == "1"
                assert response.json()["predictions"][0]["probability_yes"] == 0.1
                release.set()
                await drain(app)
                assert captured["blue"] == captured["green"] == example_request()
                report = (await c.get("/demo/shadow-report")).json()
                assert report["counts"]["shadow_completed"] == 1
                assert report["recent_events"][0]["green_version"] == "2"

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "slot,fault,status",
    [
        ("green", "unavailable", 200),
        ("green", "error", 200),
        ("green", "timeout", 200),
        ("green", "version", 200),
        ("green", "malformed", 200),
        ("green", "oversized", 200),
        ("green", "redirect", 200),
        ("blue", "unavailable", 503),
        ("blue", "error", 503),
        ("blue", "timeout", 504),
        ("blue", "version", 502),
        ("blue", "malformed", 502),
        ("blue", "oversized", 502),
        ("blue", "redirect", 502),
        ("blue", "request_id", 502),
    ],
)
def test_backend_fault_never_substitutes_green_for_blue(slot, fault, status):
    async def scenario():
        seen = []

        async def backend(request):
            target = request.url.host
            seen.append(target)
            rid = request.headers["X-Request-ID"]
            body = json.loads(request.content)
            value = payload(target, rid, body)
            if target == slot:
                if fault == "unavailable":
                    raise httpx.ConnectError("not logged", request=request)
                if fault == "timeout":
                    await asyncio.sleep(1)
                if fault == "error":
                    return httpx.Response(
                        503,
                        json={
                            "contract_version": "v1",
                            "request_id": rid,
                            "error": "model_unavailable",
                        },
                    )
                if fault == "version":
                    value["model_version"] = "999"
                if fault == "request_id":
                    value["request_id"] = "different"
                if fault == "malformed":
                    return httpx.Response(200, json={"secret": "must not be logged"})
                if fault == "oversized":
                    return httpx.Response(200, content=b"x" * 2048)
                if fault == "redirect":
                    return httpx.Response(307, headers={"Location": "http://external.example"})
            return httpx.Response(200, json=value, headers={"X-Request-ID": rid})

        app = create_app(
            Settings(blue_timeout=0.03, green_timeout=0.03, max_response_bytes=1024),
            adapter(backend),
        )
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://router"
            ) as c:
                r = await c.post("/v1/predict", json=example_request())
                assert r.status_code == status
                await drain(app)
                report = (await c.get("/demo/shadow-report")).json()
                if slot == "green":
                    assert r.json()["model_version"] == "1"
                    assert report["counts"]["shadow_failed"] == 1
                else:
                    assert "green" not in seen
                    assert report["counts"]["shadow_skipped_blue_failure"] == 1
                assert "secret" not in json.dumps(report) and "not logged" not in json.dumps(report)
                assert all(t in {"blue", "green"} for t in seen)

    asyncio.run(scenario())


def test_queue_is_bounded_and_slow_green_drops_shadow_without_blocking_clients():
    async def scenario():
        started = asyncio.Event()
        release = asyncio.Event()

        async def backend(request):
            if request.url.host == "green":
                started.set()
                await release.wait()
            rid = request.headers["X-Request-ID"]
            return httpx.Response(
                200,
                json=payload(request.url.host, rid, json.loads(request.content)),
                headers={"X-Request-ID": rid},
            )

        app = create_app(
            Settings(shadow_workers=1, shadow_queue=1, green_timeout=1, report_history=2),
            adapter(backend),
        )
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://router"
            ) as c:
                assert (await c.post("/v1/predict", json=example_request())).status_code == 200
                await asyncio.wait_for(started.wait(), 1)
                for _ in range(8):
                    assert (await c.post("/v1/predict", json=example_request())).status_code == 200
                report = (await c.get("/demo/shadow-report")).json()
                assert report["queue_depth"] == 1 and report["shadow_inflight"] == 1
                assert report["worker_count"] == report["workers_alive"] == 1
                assert report["counts"]["shadow_skipped_full"] >= 7
                assert len(report["recent_events"]) <= 2
                release.set()
                await drain(app)

    asyncio.run(scenario())


def test_blue_admission_has_no_hidden_unbounded_waiting_queue():
    async def scenario():
        entered = asyncio.Event()
        release = asyncio.Event()

        async def backend(request):
            if request.url.host == "blue":
                entered.set()
                await release.wait()
            rid = request.headers["X-Request-ID"]
            return httpx.Response(
                200,
                json=payload(request.url.host, rid, json.loads(request.content)),
                headers={"X-Request-ID": rid},
            )

        app = create_app(Settings(max_clients=1), adapter(backend))
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://router"
            ) as c:
                task = asyncio.create_task(c.post("/v1/predict", json=example_request()))
                await entered.wait()
                rejected = await c.post("/v1/predict", json=example_request())
                assert rejected.status_code == 429
                release.set()
                assert (await task).status_code == 200
                await drain(app)
                assert app.state.engine.clients == 0

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "kind,status",
    [("invalid", 422), ("extra", 422), ("query", 422), ("large", 413), ("malformed", 422)],
)
def test_invalid_input_is_rejected_before_any_backend(kind, status):
    async def scenario():
        async def forbidden(request):
            raise AssertionError("Backend must not be contacted")

        app = create_app(Settings(max_body_bytes=1024), adapter(forbidden))
        body = example_request()
        if kind == "invalid":
            body["records"][0]["age_years"] = -1
        if kind == "extra":
            body["backend"] = "http://external.example"
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://router"
            ) as c:
                content = (
                    b"x" * 1025
                    if kind == "large"
                    else b"{"
                    if kind == "malformed"
                    else json.dumps(body).encode()
                )
                r = await c.post(
                    "/v1/predict" + ("?backend=http://external.example" if kind == "query" else ""),
                    content=content,
                )
                assert r.status_code == status
                assert r.json()["error"] == "invalid_request"
                assert "records" not in json.dumps(app.state.engine.report())

    asyncio.run(scenario())


def test_slow_body_and_invalid_request_id_are_bounded():
    async def scenario():
        app = create_app(Settings(body_timeout=0.02), adapter(lambda r: httpx.Response(500)))

        async def body():
            yield b"{"
            await asyncio.sleep(1)

        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://router"
            ) as c:
                r = await c.post(
                    "/v1/predict", content=body(), headers={"X-Request-ID": "unsafe/value"}
                )
                assert r.status_code == 408
                assert r.headers["X-Request-ID"] != "unsafe/value"

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "setting",
    [
        {"shadow_queue": 0},
        {"shadow_workers": 999},
        {"blue_timeout": float("nan")},
        {"backend": "http://external.example"},
    ],
)
def test_invalid_limits_or_backend_configuration_fail_closed(setting):
    with pytest.raises((ValueError, TypeError)):
        Settings(**setting)


@pytest.mark.parametrize(
    "fault", ["none", "duplicate", "transfer", "length", "oversized", "truncated", "headers"]
)
def test_native_transport_bounds_response_framing_and_fixed_target(monkeypatch, fault):
    async def scenario():
        data = json.dumps(payload("blue", "transport-001", example_request())).encode()
        headers = (
            f"Content-Type: application/json\r\nContent-Length: {len(data)}\r\n"
            "X-Request-ID: transport-001\r\n"
        )
        if fault == "duplicate":
            headers += "Content-Length: 1\r\n"
        if fault == "transfer":
            headers += "Transfer-Encoding: chunked\r\n"
        if fault == "length":
            headers = "Content-Type: application/json\r\n"
        if fault == "oversized":
            headers = "Content-Type: application/json\r\nContent-Length: 9999999\r\n"
        if fault == "headers":
            headers += "X-Large: " + "x" * 9000 + "\r\n"
        reader = asyncio.StreamReader(limit=8192)
        reader.feed_data(
            b"HTTP/1.1 200 OK\r\n"
            + headers.encode()
            + b"\r\n"
            + (data[:-1] if fault == "truncated" else data)
        )
        reader.feed_eof()

        class Writer:
            closed = False

            def write(self, value):
                assert b"Host: blue:8000" in value

            async def drain(self):
                pass

            def close(self):
                self.closed = True

        writer = Writer()

        async def connect(host, port, **kwargs):
            assert (host, port) == ("blue", 8000)
            return reader, writer

        monkeypatch.setattr(asyncio, "open_connection", connect)
        engine = Engine(Settings(max_response_bytes=1024))
        if fault == "none":
            result = await engine.call("blue", "/v1/predict", "transport-001", example_request())
            assert result.model_version == "1"
        else:
            with pytest.raises(BackendError) as exc:
                await engine.call("blue", "/v1/predict", "transport-001", example_request())
            assert exc.value.status == 502
        assert writer.closed
        with pytest.raises(ValueError):
            await engine.call("http://external.example", "/v1/predict", "x", example_request())

    asyncio.run(scenario())
