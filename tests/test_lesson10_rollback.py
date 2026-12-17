"""Committed-release failures on fresh SQLite registries and real bundled model APIs."""

import json
import time
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from scripts import prepare_lesson10 as preparation
from scripts import watch_lesson10
from scripts.promotion_state import writer_lock
from scripts.rollback_lesson10 import RollbackPolicy, Watchdog
from scripts.shadow_router import create_app as router_app
from scripts.watch_lesson10 import RollbackIO
from src.serving import ServingSettings
from src.serving import create_app as model_app
from src.serving_contract import PredictResponse, example_request
from tests import test_lesson10_promotion as promotion_tests


@pytest.fixture(scope="module")
def synthetic_source():
    report = preparation.prepare(preparation.artifact_base() / ("stage5-source-" + uuid4().hex))
    source = (preparation.ROOT / report["evidence"]).parent
    before = preparation.fingerprint(source / "workspace")
    yield source
    assert preparation.fingerprint(source / "workspace") == before


@pytest.fixture
def release(synthetic_source):
    c, proof, io = promotion_tests.release.__wrapped__(synthetic_source)
    c.promote(proof, preparation.file_sha256(proof), expected_generation=0)
    original = io.confirm

    def confirm(version):
        original(version)
        return {
            "status": 200,
            "body": promotion_tests.payload(
                "blue" if version == "1" else "green", "probe", example_request()
            ),
            "request_id": "probe",
            "elapsed_ms": 1.0,
        }

    io.confirm = confirm
    return c, io


@pytest.mark.parametrize("value", [0, -1, True, 1.5, 101])
def test_invalid_failure_threshold_is_rejected(value):
    with pytest.raises(ValueError):
        RollbackPolicy(consecutive_failures=value)


@pytest.mark.parametrize("value", [0, -1, True, float("nan"), float("inf")])
def test_invalid_timing_is_rejected(value):
    with pytest.raises(ValueError):
        RollbackPolicy(maximum_prediction_ms=value)
    with pytest.raises(ValueError):
        RollbackPolicy(probe_interval_seconds=value)


def test_policy_loads_repository_configuration():
    assert (
        RollbackPolicy.load(preparation.ROOT / "configs/lesson10_rollback.yaml") == RollbackPolicy()
    )


def test_transient_failure_resets_and_restart_preserves_consecutive_count(release):
    c, io = release
    w = Watchdog(c, RollbackPolicy())
    good = io.confirm
    io.bad_green_reply = True
    assert w.sample()["status"] == "observing"
    io.bad_green_reply = False
    assert w.sample()["status"] == "healthy"
    io.bad_green_reply = True
    assert w.sample()["sample"]["consecutive_failures"] == 1
    w = Watchdog(c, RollbackPolicy())
    assert w.sample()["sample"]["consecutive_failures"] == 2
    result = w.sample()
    assert result["status"] == "rolled_back"
    assert result["attempt_seconds"] >= 0
    assert c.store.aliases() == {"champion": "1", "challenger": "2"}
    assert c.reader() == "blue"
    good("1")
    with pytest.raises(ValueError, match="completed rollback"):
        w.sample()
    with pytest.raises(ValueError):
        w.resume()


@pytest.mark.parametrize("fault", ["blue_down", "drain", "confirmation", "alias_crash"])
def test_failed_rollback_blocks_traffic_and_explicit_resume_restores_blue(release, fault):
    c, io = release
    w = Watchdog(c, RollbackPolicy(consecutive_failures=1))
    io.bad_green_reply = True
    good_confirm, good_ready, good_drain = io.confirm, io.blue_ready, io.quiesce
    good_rollback = c.store.rollback

    def unavailable(*args, **kwargs):
        raise OSError("private diagnostic text must not be persisted")

    if fault == "blue_down":
        io.blue_ready = unavailable
    elif fault == "drain":
        io.quiesce = unavailable
    elif fault == "confirmation":
        io.confirm = unavailable
    else:

        def interrupted(*args, **kwargs):
            good_rollback(*args, **kwargs)
            raise OSError("interrupted after an applied registry receipt")

        c.store.rollback = interrupted
    with pytest.raises(OSError):
        w.sample()
    assert c.reader.snapshot()["phase"] == "blocked"
    with pytest.raises(ValueError):
        c.reader()
    assert c.events()[-1]["phase"] == "rollback_failed"
    assert "private diagnostic" not in json.dumps(c.events())
    with pytest.raises(ValueError, match="explicit resume"):
        w.sample()
    io.confirm, io.blue_ready, io.quiesce = good_confirm, good_ready, good_drain
    c.store.rollback = good_rollback
    result = w.resume()
    assert result["resumed"] is True
    assert result["status"] == "rolled_back"
    assert c.reader() == "blue"
    assert c.store.aliases()["champion"] == "1"


def test_policy_change_stale_routing_and_parallel_writer_cannot_trigger_rollback(release):
    c, io = release
    w = Watchdog(c, RollbackPolicy())
    io.bad_green_reply = True
    w.sample()
    with pytest.raises(ValueError, match="policy"):
        Watchdog(c, RollbackPolicy(consecutive_failures=1)).sample()
    with writer_lock(c.directory), pytest.raises(OSError):
        w.sample()
    state = c.reader.snapshot()
    c.reader.replace(state["generation"], "green", "active")
    with pytest.raises(ValueError, match="identity mismatch"):
        w.sample()
    assert c.store.aliases()["champion"] == "2"


def test_latency_and_invalid_measurements_are_failures_without_raw_payloads(release):
    c, io = release
    w = Watchdog(c, RollbackPolicy())
    good = io.confirm
    for measurement, reason in [(501, "prediction_latency"), (float("nan"), "invalid_latency")]:

        def slow(version, measurement=measurement):
            reply = good(version)
            reply["elapsed_ms"] = measurement
            return reply

        io.confirm = slow
        result = w.sample()
        assert result["sample"]["reason"] == reason
    assert c.reader() == "green"
    assert "records" not in json.dumps(c.events()[-2:])


def test_missing_receipt_prevents_alias_change_and_leaves_route_blocked(release):
    c, io = release
    receipt = next(e["receipt"] for e in c.events() if e["phase"] == "registry_green")
    (c.store.directory / receipt["event"]).unlink()
    io.bad_green_reply = True
    with pytest.raises(OSError):
        Watchdog(c, RollbackPolicy(consecutive_failures=1)).sample()
    assert c.store.aliases()["champion"] == "2"
    assert c.reader.snapshot()["phase"] == "blocked"


def test_uncommitted_release_and_corrupt_journal_never_qualify_for_rollback(release):
    c, io = release
    w = Watchdog(c, RollbackPolicy())
    committed = next(p for p in c.journal.glob("*.json") if "committed" in p.name)
    original = committed.read_bytes()
    committed.unlink()
    with pytest.raises(ValueError, match="committed GREEN"):
        w.sample()
    committed.write_bytes(original)
    broken = json.loads(original)
    broken["previous_sha256"] = "0" * 64
    committed.write_text(json.dumps(broken), encoding="utf-8")
    with pytest.raises(ValueError, match="journal integrity"):
        w.sample()
    assert c.reader() == "green"
    assert c.store.aliases()["champion"] == "2"


def test_rollback_drain_ignores_historical_failures_but_rejects_pending_work():
    io = RollbackIO(None, None)
    report = {
        "counts": {"green_failed": 3, "shadow_failed": 2},
        "queue_depth": 0,
        "shadow_inflight": 0,
        "active_clients": 0,
    }
    io.probe = lambda mode: report
    assert io.quiesce() == report
    report["active_clients"] = 1
    with pytest.raises(ValueError):
        io.quiesce()


def test_cli_requires_explicit_execution_before_loading_release(monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        [
            "watch_lesson10",
            "--release",
            "unused",
            "--manifest-sha256",
            "unused",
            "--runtime-sha256",
            "unused",
        ],
    )

    def forbidden(*args):
        pytest.fail("Release must not be opened before explicit execution")

    monkeypatch.setattr(watch_lesson10, "load_controller", forbidden)
    with pytest.raises(SystemExit) as stopped:
        watch_lesson10.main()
    assert stopped.value.code == 2


def test_cli_rejects_untrusted_anchors_before_opening_registry():
    directory = preparation.artifact_base() / ("stage5-anchors-" + uuid4().hex)
    (directory / "control").mkdir(parents=True)
    preparation.write_json(directory / "control/release.json", {})
    preparation.write_json(directory / "runtime-plan.json", {})
    with pytest.raises(ValueError, match="Release anchor mismatch"):
        watch_lesson10.load_controller(directory, "0" * 64, "0" * 64)
    with pytest.raises(ValueError, match="Runtime plan anchor mismatch"):
        watch_lesson10.load_controller(
            directory, preparation.file_sha256(directory / "control/release.json"), "0" * 64
        )
    assert not (directory / "registry").exists()


def test_docker_blue_verification_checks_previous_image_without_needing_green():
    container = {
        "Image": "sha256:accepted",
        "Config": {"User": "10001:10001"},
        "HostConfig": {"ReadonlyRootfs": True, "PortBindings": {}},
        "NetworkSettings": {"Networks": {"internal-demo": {}}},
        "Mounts": [{"Type": "bind", "RW": False}],
    }
    calls = []

    def command(*args):
        calls.append(args)
        return "blue-id" if "ps" in args else json.dumps([container])

    runtime = SimpleNamespace(
        command=command,
        environment={
            "BANK_SHADOW_IMAGE": "sha256:accepted",
            "BANK_SHADOW_NETWORK": "internal-demo",
        },
    )
    io = RollbackIO(runtime, {"project": "accepted", "local_image_id": "sha256:accepted"})
    io.probe = lambda mode: calls.append(mode)
    io.blue_ready()
    assert calls[-1] == "blue_ready"
    assert "green" not in str(calls)
    container["Image"] = "sha256:wrong"
    with pytest.raises(ValueError, match="image/isolation"):
        io.blue_ready()


def test_real_model_api_detects_failure_and_returns_blue_after_automatic_rollback(release):
    c, _ = release
    with ExitStack() as stack:
        models = {
            slot: stack.enter_context(
                TestClient(
                    model_app(
                        ServingSettings(
                            bundle=Path(item["bundle"]), receipt_sha256=item["receipt_sha256"]
                        )
                    )
                )
            )
            for slot, item in c.manifest["models"].items()
        }

        async def exchange(slot, path, request_id, body):
            client = models[slot]
            headers = {"X-Request-ID": request_id}
            response = (
                client.post(path, json=body, headers=headers)
                if body is not None
                else client.get(path, headers=headers)
            )
            return response.status_code, dict(response.headers), response.content

        router = stack.enter_context(TestClient(router_app(transport=exchange, routing=c.reader)))

        class HTTP:
            def confirm(self, version):
                started = time.monotonic()
                response = router.post(
                    "/v1/predict", json=example_request(), headers={"X-Request-ID": "game-day"}
                )
                if response.status_code != 200:
                    raise ValueError("Prediction unavailable")
                parsed = PredictResponse.model_validate(response.json())
                if parsed.model_version != version or parsed.request_id != "game-day":
                    raise ValueError("Wrong actual model response")
                return {
                    "status": response.status_code,
                    "body": response.json(),
                    "request_id": response.headers["X-Request-ID"],
                    "elapsed_ms": (time.monotonic() - started) * 1000,
                }

            def blue_ready(self):
                assert models["blue"].get("/health/ready").status_code == 200

            def quiesce(self):
                assert router.get("/v1/predict").status_code == 405
                report = router.get("/demo/shadow-report").json()
                if any(report[k] for k in ("queue_depth", "shadow_inflight", "active_clients")):
                    raise ValueError("Pending work")

        c.io = HTTP()
        assert c.io.confirm("2")["body"]["model_version"] == "2"
        # Simulate unavailable GREEN in this fresh API instance, preserving its bundle bytes.
        models["green"].app.state.loaded = None
        assert router.get("/health/ready").status_code == 503
        watchdog = Watchdog(c, RollbackPolicy())
        assert watchdog.sample()["status"] == "observing"
        assert watchdog.sample()["status"] == "observing"
        result = watchdog.sample()
        assert result["status"] == "rolled_back"
        assert router.get("/health/ready").status_code == 200
        assert c.io.confirm("1")["body"]["model_version"] == "1"
        assert c.store.aliases() == {"champion": "1", "challenger": "2"}
        preparation.write_json(c.directory / "stage5-game-day.json", result)
