"""Stage-4 gates and transaction failures on new real SQLite registries; synthetic HTTP double."""

import asyncio
import json
import os
import shutil
import time
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from scripts.prepare_lesson10 import (
    ROOT,
    artifact_base,
    file_sha256,
    fingerprint,
    prepare,
    read_json,
    write_json,
)
from scripts.promote_lesson10 import POLICY, Controller, validate_shadow
from scripts.promotion_data import record_hash, records
from scripts.promotion_state import RouteReader, atomic_json, writer_lock
from scripts.shadow_router import create_app
from src.registry import LocalRegistry
from tests.test_shadow_router import adapter, payload


@pytest.fixture(scope="module")
def promotion_source():
    configured = os.environ.get("BANK_PROMOTION_TEST_EVIDENCE")
    if configured:
        source = Path(configured).resolve().parent
    else:
        report = prepare(artifact_base() / ("stage4-source-" + uuid4().hex))
        source = (ROOT / report["evidence"]).parent
    before = fingerprint(source / "workspace")
    yield source
    assert fingerprint(source / "workspace") == before


def shadow_proof():
    return {
        "observations": [
            {
                "record_sha256": record_hash(r),
                "request_id": str(i),
                "status": 200,
                "blue_version": "1",
                "green_version": "2",
                "completed": True,
                "record_count": 1,
                "blue_ms": 1.0,
                "green_ms": 1.0,
            }
            for i, r in enumerate(records())
        ],
        "delta_counts": {"shadow_enqueued": 200, "shadow_completed": 200, "blue_completed": 200},
        "queue_depth": 0,
        "shadow_inflight": 0,
        "session_counts": {"shadow_enqueued": 200, "shadow_completed": 200, "blue_completed": 200},
    }


class IO:
    """Test transport checks actual routing state; real Docker coverage is recorded separately."""

    def __init__(self, reader):
        self.reader = reader
        self.green_available = True
        self.bad_green_reply = False

    def preflight(self, manifest):
        if not self.green_available:
            raise ValueError("Green unavailable")

    def confirm(self, version):
        slot = self.reader()
        if {"blue": "1", "green": "2"}[slot] != version or version == "2" and self.bad_green_reply:
            raise ValueError("Actual reply has wrong version")

    def quiesce(self):
        with pytest.raises(ValueError):
            self.reader()

    def blue_ready(self):
        pass

    def shadow_health(self):
        pass


@pytest.fixture
def release(promotion_source):
    directory = artifact_base() / ("stage4-release-" + uuid4().hex)
    directory.mkdir()
    (directory / "control").mkdir()
    evidence = read_json(promotion_source / "evidence.json")
    store = LocalRegistry(directory / "registry", name="bank-marketing-lesson10-demo")
    models = {}
    for slot in ["blue", "green"]:
        source = evidence["models"][slot]
        bundle = promotion_source / "workspace" / source["bundle"]
        version = store.register(bundle / "package", source["package_manifest_sha256"])
        models[slot] = {
            **source,
            "bundle": str(bundle),
            "release_packaging_run_id": store.client.get_model_version(store.name, version).run_id,
        }
    store.challenger("1")
    store.promote("1", expected=None, approved=True)
    store.challenger("2")
    manifest = {
        "release_id": "test-release",
        "scope": "lesson10_stage4_synthetic",
        "policy": POLICY,
        "security_accepted": False,
        "model_name": store.name,
        "models": models,
        "files": {},
    }
    write_json(directory / "control/release.json", manifest)
    digest = file_sha256(directory / "control/release.json")
    atomic_json(
        directory / "control/route.json",
        {
            "release_id": "test-release",
            "manifest_sha256": digest,
            "generation": 0,
            "slot": "blue",
            "version": "1",
            "phase": "active",
            "valid_until": None,
        },
    )
    reader = RouteReader(directory / "control", "test-release", digest)
    io = IO(reader)
    controller = Controller(directory, digest, store, io)
    proof = shadow_proof()
    proof.update(release_id="test-release", manifest_sha256=digest)
    path = directory / "shadow.json"
    write_json(path, proof)
    return controller, path, io


def test_200_unique_synthetic_records_and_shadow_gate():
    assert len({record_hash(r) for r in records()}) == 200
    assert validate_shadow(shadow_proof())["unique_completed_records"] == 200


@pytest.mark.parametrize(
    "fault",
    [
        "few",
        "duplicate",
        "skipped",
        "failed",
        "pending",
        "version",
        "latency",
        "nan",
        "uncompleted",
    ],
)
def test_shadow_rejection_does_not_count_skips_as_success(fault):
    proof = shadow_proof()
    if fault == "few":
        proof["observations"].pop()
    if fault == "duplicate":
        proof["observations"][1]["record_sha256"] = proof["observations"][0]["record_sha256"]
    if fault == "skipped":
        proof["delta_counts"]["shadow_skipped_full"] = 1
    if fault == "failed":
        proof["delta_counts"]["shadow_failed"] = 1
    if fault == "pending":
        proof["queue_depth"] = 1
    if fault == "version":
        proof["observations"][0]["green_version"] = "999"
    if fault == "latency":
        proof["observations"][0]["green_ms"] = 501
    if fault == "nan":
        proof["observations"][0]["green_ms"] = float("nan")
    if fault == "uncompleted":
        proof["observations"][0]["completed"] = False
    with pytest.raises(ValueError):
        validate_shadow(proof)


def test_successful_promotion_requires_registry_and_router_agreement(release):
    c, path, _ = release
    result = c.promote(path, file_sha256(path), expected_generation=0)
    assert result["status"] == "PASS"
    assert c.store.aliases() == {"champion": "2", "challenger": "2"}
    assert c.reader() == "green" and c.reader.snapshot()["phase"] == "active"
    assert c.events()[-1]["phase"] == "committed"
    with pytest.raises(ValueError):
        c.recover()
    with pytest.raises(ValueError):
        c.promote(path, file_sha256(path), expected_generation=0)
    with pytest.raises(ValueError):
        c.recover()
    assert c.reader() == "green"


@pytest.mark.parametrize(
    "fault",
    [
        "bundle",
        "green_unavailable",
        "version_conflict",
        "bad_shadow",
        "missing_proof",
        "proof_anchor",
        "model_version",
        "alias",
    ],
)
def test_rejected_promotion_preserves_blue(release, fault):
    c, path, io = release
    expected = 0
    digest = file_sha256(path)
    if fault == "bundle":
        source = c.manifest["models"]["green"]
        target = c.directory / "corrupt-bundle"
        shutil.copytree(source["bundle"], target)
        (target / "package/model/model.skops").write_bytes(b"BROKEN")
        c.manifest["models"]["green"] = {**source, "bundle": str(target)}
    if fault == "green_unavailable":
        io.green_available = False
    if fault == "version_conflict":
        expected = 999
    if fault == "bad_shadow":
        proof = read_json(path)
        proof["delta_counts"]["shadow_skipped_full"] = 1
        changed = c.directory / "failed-shadow.json"
        write_json(changed, proof)
        path = changed
        digest = file_sha256(path)
    if fault == "missing_proof":
        path = c.directory / "missing.json"
    if fault == "proof_anchor":
        digest = "0" * 64
    if fault == "model_version":
        c.manifest["models"]["green"]["version"] = "999"
    if fault == "alias":
        c.store.challenger("1")
    with pytest.raises((ValueError, FileNotFoundError)):
        c.promote(path, digest, expected_generation=expected)
    assert c.reader() == "blue" and c.store.aliases()["champion"] == "1"
    assert not any(e["phase"] == "intent" for e in c.events())


def test_parallel_attempt_is_rejected_by_os_lock(release):
    c, path, _ = release
    with writer_lock(c.directory), pytest.raises(OSError):
        c.promote(path, file_sha256(path), expected_generation=0)
    assert c.reader() == "blue" and c.store.aliases()["champion"] == "1"


def test_interruption_after_alias_is_fail_closed_and_explicitly_recoverable(release):
    c, path, _ = release

    class Crash(BaseException):
        pass

    def checkpoint(phase):
        assert phase == "after_alias"
        raise Crash()

    with pytest.raises(Crash):
        c.promote(path, file_sha256(path), expected_generation=0, checkpoint=checkpoint)
    assert c.store.aliases()["champion"] == "2"
    with pytest.raises(ValueError):
        c.reader()
    restarted = Controller(c.directory, c.reader.manifest_sha256, c.store, c.io)
    restarted.recover()
    assert restarted.store.aliases()["champion"] == "1" and restarted.reader() == "blue"
    assert restarted.events()[-1]["phase"] == "recovered_blue"


def test_wrong_actual_http_version_compensates_to_confirmed_blue(release):
    c, path, io = release
    io.bad_green_reply = True
    with pytest.raises(ValueError):
        c.promote(path, file_sha256(path), expected_generation=0)
    assert c.store.aliases()["champion"] == "1" and c.reader() == "blue"
    assert c.events()[-1]["phase"] == "recovered_blue"


def test_expired_verification_cannot_commit_green(release):
    c, path, io = release
    original = io.confirm

    def expire(version):
        original(version)
        if version == "2":
            state = read_json(c.control / "route.json")
            state["valid_until"] = time.time() - 1
            atomic_json(c.control / "route.json", state)

    io.confirm = expire
    with pytest.raises(ValueError):
        c.promote(path, file_sha256(path), expected_generation=0)
    assert c.reader() == "blue" and c.store.aliases()["champion"] == "1"


def test_quiescence_failure_is_compensated_before_alias_update(release):
    c, path, io = release

    def fail():
        raise TimeoutError("Quiescence failed")

    io.quiesce = fail
    with pytest.raises(TimeoutError):
        c.promote(path, file_sha256(path), expected_generation=0)
    assert c.reader() == "blue" and c.store.aliases()["champion"] == "1"


def test_low_quality_is_rejected_by_existing_real_registry_gate(release):
    c, _, _ = release
    package = c.directory / "bad-quality-package"
    shutil.copytree(c.store.package_path("2"), package)
    metadata = read_json(package / "lineage.json")
    metadata["metrics"]["average_precision"] = 0.0
    (package / "lineage.json").write_text(json.dumps(metadata), encoding="utf-8")
    manifest = {
        p.relative_to(package).as_posix(): file_sha256(p)
        for p in package.rglob("*")
        if p.is_file() and p.name != "manifest.json"
    }
    (package / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    version = c.store.register(package, file_sha256(package / "manifest.json"))
    c.store.challenger(version)
    with pytest.raises(ValueError, match="AP/recall"):
        c.store.check(version)
    with pytest.raises(ValueError, match="AP/recall"):
        c.store.promote(version, expected="1", approved=True)
    assert c.store.aliases()["champion"] == "1" and c.reader() == "blue"


def test_route_generation_missing_manifest_and_pending_lease_fail_closed(release):
    c, _, _ = release
    with writer_lock(c.directory):
        with pytest.raises(ValueError):
            c.reader.replace(999, "green", "active")
        state = c.reader.replace(0, "green", "verifying", lease=0.01)
    time.sleep(0.02)
    with pytest.raises(ValueError):
        c.reader()
    with writer_lock(c.directory):
        c.reader.replace(state["generation"], "blue", "active")
    assert c.reader() == "blue"
    (c.control / "route.json").write_bytes(b"{}")

    async def scenario():
        app = create_app(routing=c.reader)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://router"
            ) as client:
                from src.serving_contract import example_request

                assert (await client.post("/v1/predict", json=example_request())).status_code == 503

    asyncio.run(scenario())


def test_router_switches_without_recreation_and_preserves_request_id(release):
    c, _, _ = release

    async def scenario():
        async def backend(request):
            rid = request.headers["X-Request-ID"]
            return httpx.Response(
                200,
                json=payload(request.url.host, rid, json.loads(request.content)),
                headers={"X-Request-ID": rid},
            )

        app = create_app(transport=adapter(backend), routing=c.reader)
        from src.serving_contract import example_request

        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://router"
            ) as client:
                first = await client.post("/v1/predict", json=example_request())
                assert first.json()["model_version"] == "1"
                await app.state.engine.queue.join()
                with writer_lock(c.directory):
                    c.reader.replace(0, "green", "active")
                second = await client.post(
                    "/v1/predict", json=example_request(), headers={"X-Request-ID": "same-id"}
                )
                assert second.json()["model_version"] == "2"
                assert second.json()["request_id"] == second.headers["X-Request-ID"] == "same-id"
                assert app.state.engine.counts["shadow_enqueued"] == 1

    asyncio.run(scenario())
