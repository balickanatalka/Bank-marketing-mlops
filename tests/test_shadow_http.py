"""Explicitly enabled real Docker HTTP tests; keep the accepted stage-2 slots intact."""

import json
import os
from pathlib import Path
from uuid import uuid4

import pytest

from scripts.prepare_lesson10 import artifact_base, write_json
from scripts.run_shadow_demo import CASES, fault_case, start, verify_slots

pytestmark = pytest.mark.skipif(
    os.environ.get("BANK_SHADOW_DOCKER_TESTS") != "1", reason="Explicit Docker session required"
)


@pytest.fixture(scope="module")
def running():
    demo, accepted = start(
        Path(os.environ["BANK_SHADOW_STAGE2_PLAN"]),
        os.environ["BANK_SHADOW_STAGE2_SHA256"],
        artifact_base() / ("stage3-live-" + uuid4().hex),
    )
    yield demo, accepted
    # Leave only this positive router and the original API pair available for review.
    verify_slots(demo, accepted)
    identifier = demo.compose("ps", "--quiet", "router").strip()
    runtime = json.loads(demo.command("docker", "inspect", identifier))[0]
    assert runtime["Image"] == accepted["local_image_id"]
    assert runtime["Config"]["User"] == "10001:10001"
    assert runtime["HostConfig"]["ReadonlyRootfs"] and not runtime["HostConfig"]["PortBindings"]
    assert all(not v["RW"] for v in runtime["Mounts"] if v["Type"] == "bind")
    write_json(demo.directory / "runtime-after.json", runtime)
    demo.compose("logs", "--no-color", "router")


def test_real_blue_response_and_green_shadow_on_existing_model_slots(running):
    demo, _ = running
    result = demo.probe("positive")
    assert result["status"] == "PASS"
    assert result["validation"]["direct_versions"] == ["1", "2"]
    assert result["report"]["counts"]["shadow_completed"] == 6


@pytest.mark.parametrize("case", sorted(CASES))
def test_real_isolated_backend_faults_and_overload(running, case):
    demo, accepted = running
    result = fault_case(demo, accepted, case)
    assert result["status"] == "PASS"
