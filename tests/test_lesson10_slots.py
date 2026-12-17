"""Stage-2 policy tests and explicitly enabled real Docker/HTTP integration tests."""

import os
import urllib.error
from pathlib import Path
from uuid import uuid4

import pytest
import yaml

from scripts import demo_lesson10 as demo
from scripts import probe_lesson10_slots as probe

IMAGE = "sha256:" + "a" * 64
DOCKER_ENABLED = os.environ.get("BANK_MARKETING_STAGE2_RUN") == "1"
integration = pytest.mark.skipif(not DOCKER_ENABLED, reason="Explicit stage-2 Docker run required")


@pytest.fixture
def config(tmp_path):
    document = yaml.safe_load((demo.ROOT / "compose.demo.yaml").read_text(encoding="utf-8"))
    bundles = {slot: tmp_path / slot for slot in ("blue", "green")}
    script = tmp_path / "probe.py"
    for name, service in document["services"].items():
        service["image"] = IMAGE
        service["networks"] = {"demo": {}}
        for volume in service["volumes"]:
            target = volume["target"]
            volume["source"] = str(
                script
                if target == "/probe.py"
                else bundles[name]
                if name != "probe"
                else bundles[target.rsplit("/", 1)[-1]]
            )
    return document, bundles, script


def test_compose_policy_accepts_only_private_existing_image(config):
    document, bundles, script = config
    demo.validate_compose(document, IMAGE, bundles, script)


@pytest.mark.parametrize(
    "field,value",
    [
        ("image", "bank-marketing-api:latest"),
        ("pull_policy", "always"),
        ("build", "."),
        ("ports", ["8000:8000"]),
        ("user", "root"),
        ("read_only", False),
        ("privileged", True),
        ("network_mode", "host"),
        ("cap_add", ["SYS_ADMIN"]),
        ("cap_drop", []),
        ("security_opt", []),
        ("depends_on", {"green": {}}),
        ("command", ["python", "other_api.py"]),
    ],
)
def test_compose_rejects_weakened_runtime(config, field, value):
    document, bundles, script = config
    document["services"]["blue"][field] = value
    with pytest.raises(ValueError):
        demo.validate_compose(document, IMAGE, bundles, script)


def test_external_network_is_forbidden(config):
    document, bundles, script = config
    document["networks"]["demo"]["internal"] = False
    with pytest.raises(ValueError, match="internal network"):
        demo.validate_compose(document, IMAGE, bundles, script)


@pytest.mark.parametrize("service", ["blue", "probe"])
def test_socket_or_writable_mount_is_forbidden(config, service):
    document, bundles, script = config
    document["services"][service]["volumes"][0]["source"] = "/var/run/docker.sock"
    with pytest.raises(ValueError):
        demo.validate_compose(document, IMAGE, bundles, script)
    document["services"][service]["volumes"][0]["read_only"] = False
    with pytest.raises(ValueError):
        demo.validate_compose(document, IMAGE, bundles, script)


def test_unknown_project_cannot_be_stopped(tmp_path):
    with pytest.raises(ValueError, match="project name"):
        demo.Slots(tmp_path, {"project": "historical-project"})


def test_latest_or_other_mutable_tag_is_rejected_before_docker(tmp_path):
    with pytest.raises(ValueError, match="immutable"):
        demo.start(Path("missing"), "0" * 64, Path("missing"), "latest", tmp_path / "output")
    assert not (tmp_path / "output").exists()


def test_probe_cannot_target_an_external_host():
    with pytest.raises(ValueError, match="probe target"):
        probe.request("http://external.example", "/v1/predict", {})


def test_probe_rejects_a_reachable_stopped_slot(monkeypatch):
    monkeypatch.setattr(probe, "request", lambda *a, **k: (200, {}))
    with pytest.raises(ValueError, match="unexpectedly reachable"):
        probe.check_slot("blue", {"unavailable": True}, {})


def test_probe_recognizes_connection_failure_without_mocking_the_slot_state(monkeypatch):
    def unavailable(*args, **kwargs):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(probe, "request", unavailable)
    assert probe.check_slot("green", {"unavailable": True}, {})["reachable"] is False


@pytest.fixture(scope="module")
def slots():
    if not DOCKER_ENABLED:
        pytest.skip("Explicit Docker test session required")
    output = demo.artifact_base() / ("stage2-live-" + uuid4().hex)
    session = demo.start(
        Path(os.environ["BANK_MARKETING_STAGE2_EVIDENCE"]),
        os.environ["BANK_MARKETING_STAGE2_SHA256"],
        Path(os.environ["BANK_MARKETING_STAGE2_IMAGE_ARCHIVE"]),
        os.environ["BANK_MARKETING_STAGE2_IMAGE_INDEX"],
        output,
    )
    yield session
    # Keep the verified positive pair available for the next separately approved stage.
    check = session.probe()
    demo.write_json(
        session.directory / "tests-completed.json",
        {"status": "PASS", "probe": check, "containers": session.inspect()},
    )


@integration
def test_real_two_slots_are_ready_use_same_image_and_have_no_host_ports(slots):
    state = slots.inspect()
    result = slots.probe()
    assert state["blue"]["running"] and state["green"]["running"]
    assert state["blue"]["image_id"] == state["green"]["image_id"]
    for slot, version in [("blue", "1"), ("green", "2")]:
        assert result["slots"][slot]["ready_status"] == 200
        assert result["slots"][slot]["model_version"] == version
        assert result["slots"][slot]["invalid_input_status"] == 422
        assert state[slot]["published_ports"] == {}
        assert state[slot]["internal_network"] is True
    demo.write_json(slots.directory / "positive-http.json", result)


@integration
def test_real_models_are_independent_and_have_different_predictions(slots):
    expected = slots.plan["expected_http"]
    assert expected["blue"]["source_model_sha256"] != expected["green"]["source_model_sha256"]
    actual = slots.probe()["slots"]
    assert actual["blue"]["predictions"] != actual["green"]["predictions"]


@integration
@pytest.mark.parametrize("slot", ["blue", "green"])
def test_real_unavailable_slot_does_not_stop_its_peer(slots, slot):
    result = demo.unavailable_case(slots, slot)
    peer = "green" if slot == "blue" else "blue"
    assert result["during_failure"]["slots"][slot]["reachable"] is False
    assert result["during_failure"]["slots"][peer]["ready_status"] == 200
    assert result["same_version_restarted"]["slots"][slot]["ready_status"] == 200
    demo.write_json(slots.directory / f"unavailable-{slot}.json", result)


@integration
@pytest.mark.parametrize(
    "slot,fault", [(s, f) for s in ["blue", "green"] for f in ["missing", "corrupt"]]
)
def test_real_missing_or_corrupt_bundle_fails_closed_and_peer_works(slots, slot, fault):
    result = demo.bad_bundle_case(slots, slot, fault)
    peer = "green" if slot == "blue" else "blue"
    assert result["probe"]["slots"][slot]["live_status"] == 200
    assert result["probe"]["slots"][slot]["ready_status"] == 503
    assert result["probe"]["slots"][slot]["prediction_status"] == 503
    assert result["probe"]["slots"][peer]["ready_status"] == 200
    assert slots.probe()["slots"][slot]["ready_status"] == 200
    demo.write_json(slots.directory / f"fault-{slot}-{fault}.json", result)
