"""Read-only registry checks and real synthetic HTTP after the single live promotion."""

import os
from pathlib import Path

import pytest

from scripts.demo_lesson10 import load_session
from scripts.prepare_lesson10 import artifact_base, file_sha256, read_json, write_json
from scripts.promote_lesson10 import Controller, validate_shadow
from scripts.run_promotion_demo import ReleaseIO
from scripts.run_shadow_demo import Demo
from src.registry import LocalRegistry

pytestmark = pytest.mark.skipif(
    os.environ.get("BANK_PROMOTION_HTTP_TESTS") != "1",
    reason="Explicit approved live release required",
)


@pytest.fixture(scope="module")
def live():
    directory = Path(os.environ["BANK_PROMOTION_RELEASE"]).resolve()
    assert directory.is_relative_to(artifact_base())
    expected = os.environ["BANK_PROMOTION_MANIFEST_SHA256"]
    assert file_sha256(directory / "control/release.json") == expected
    manifest = read_json(directory / "control/release.json")
    plan = read_json(directory / "runtime-plan.json")
    previous = read_json(Path(manifest["source_stage3"]["path"]))
    assert (
        file_sha256(Path(manifest["source_stage3"]["path"])) == manifest["source_stage3"]["sha256"]
    )
    accepted = load_session(Path(previous["stage2_plan"]), previous["stage2_sha256"]).plan
    runtime = Demo(
        directory, plan["project"], plan["environment"], directory / "compose.demo.promotion.yaml"
    )
    store = LocalRegistry(directory / "registry", name=manifest["model_name"])
    io = ReleaseIO(runtime, accepted)
    c = Controller(directory, expected, store, io)
    yield c, io
    write_json(
        directory / "post-promotion-tests.json",
        {"status": "PASS", "aliases": store.aliases(), "routing": c.reader.snapshot()},
    )


def test_actual_green_http_contract_request_id_and_routing_agree(live):
    c, io = live
    result = io.confirm("2")
    assert result["status"] == 200 and result["body"]["model_version"] == "2"
    assert c.reader() == "green" and c.store.aliases() == {"champion": "2", "challenger": "2"}


def test_blue_v1_and_both_original_slots_remain_healthy(live):
    c, io = live
    io.preflight(c.manifest)
    direct = io.probe("preflight")
    assert direct["blue"]["body"]["model_version"] == "1"
    assert direct["green"]["body"]["model_version"] == "2"


def test_complete_shadow_evidence_and_committed_journal_are_bound_to_release(live):
    c, _ = live
    proof = read_json(c.directory / "shadow.json")
    assert proof["release_id"] == c.manifest["release_id"]
    assert proof["manifest_sha256"] == c.reader.manifest_sha256
    assert validate_shadow(proof)["unique_completed_records"] == 200
    event = c.events()[-1]
    assert event["phase"] == "committed"
    assert event["result"]["gates"]["proof_sha256"] == file_sha256(c.directory / "shadow.json")


def test_green_active_does_not_enqueue_more_green_shadow(live):
    _, io = live
    before = io.probe("quiesce")
    io.confirm("2")
    after = io.probe("quiesce")
    assert after["active_slot"] == "green"
    assert before["counts"]["shadow_enqueued"] == after["counts"]["shadow_enqueued"]
    assert after["queue_depth"] == after["shadow_inflight"] == 0
