"""Prepare one new local release registry and execute its explicitly approved promotion."""

import argparse
import json
import os
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

from scripts.demo_lesson10 import load_session
from scripts.prepare_lesson10 import ROOT, artifact_base, file_sha256, read_json, verify, write_json
from scripts.promote_lesson10 import POLICY, Controller
from scripts.promotion_state import atomic_json
from scripts.run_shadow_demo import Demo, verify_slots
from scripts.shadow_router import Settings
from src.registry import LocalRegistry


class ReleaseIO:
    """Collect only real internal HTTP and local Docker evidence; never change model containers."""

    def __init__(self, runtime, accepted):
        self.runtime, self.accepted = runtime, accepted

    def probe(self, mode, expected="1"):
        self.runtime.environment.update(BANK_PROMOTION_MODE=mode, BANK_PROMOTION_EXPECTED=expected)
        result = json.loads(
            self.runtime.compose("run", "--rm", "--no-deps", "--pull", "never", "probe")
        )
        write_json(
            self.runtime.directory / ("http-" + mode + "-" + uuid4().hex[:8] + ".json"), result
        )
        return result

    def preflight(self, manifest):
        verify_slots(self.runtime, self.accepted)
        identifier = self.runtime.compose("ps", "--quiet", "release-router").strip()
        current = json.loads(self.runtime.command("docker", "inspect", identifier))[0]
        host = current["HostConfig"]
        if (
            current["Image"] != manifest["image"]["image_index_digest"]
            or current["Config"]["User"] != "10001:10001"
            or not host["ReadonlyRootfs"]
            or host.get("PortBindings")
            or "ALL" not in host["CapDrop"]
            or "no-new-privileges:true" not in host["SecurityOpt"]
            or set(current["NetworkSettings"]["Networks"]) != {manifest["network"]}
            or any(m["RW"] for m in current["Mounts"] if m["Type"] == "bind")
        ):
            raise ValueError("Release router isolation/image mismatch")
        write_json(self.runtime.directory / ("runtime-" + uuid4().hex[:8] + ".json"), current)
        self.probe("preflight")

    def confirm(self, version):
        return self.probe("confirm", version)

    def quiesce(self):
        return self.shadow_health()

    def shadow_health(self):
        result = self.probe("quiesce")
        if any(
            result["counts"].get(k, 0)
            for k in ["shadow_failed", "shadow_skipped_full", "blue_failed", "client_overloaded"]
        ):
            raise ValueError("Release-wide shadow failures block promotion")
        return result

    def blue_ready(self):
        self.probe("blue_ready")


def prepare(stage3_plan, expected_sha256, output):
    """Re-register exact verified packages in a new registry, preserving every old SQLite DB."""
    stage3_plan = stage3_plan.resolve()
    if file_sha256(stage3_plan) != expected_sha256:
        raise ValueError("Stage-3 anchor mismatch")
    previous = read_json(stage3_plan)
    if previous["scope"] != "lesson10_stage3" or previous["security_accepted"] is not False:
        raise ValueError("Not an accepted synthetic stage-3 session")
    for name, digest in previous["files"].items():
        if Path(name).name != name or file_sha256(stage3_plan.parent / name) != digest:
            raise ValueError("Stage-3 frozen file mismatch")
    accepted = load_session(Path(previous["stage2_plan"]), previous["stage2_sha256"]).plan
    source = Path(accepted["stage1"]["evidence"])
    verify(source, accepted["stage1"]["sha256"])
    stage1 = read_json(source)
    output = output.resolve()
    if output == artifact_base() or not output.is_relative_to(artifact_base()):
        raise ValueError("Invalid release output")
    if any((p / "evidence.json").exists() for p in [output.parent, *output.parents]):
        raise ValueError("Protected prepared workspace")
    output.mkdir(parents=True, exist_ok=False)
    (output / "control").mkdir()
    for name in [
        "shadow_router.py",
        "promotion_state.py",
        "promotion_router.py",
        "promotion_data.py",
        "promotion_probe.py",
        "promote_lesson10.py",
        "run_promotion_demo.py",
    ]:
        shutil.copyfile(ROOT / "scripts" / name, output / name)
    for name in ["compose.demo.shadow.yaml", "compose.demo.promotion.yaml"]:
        shutil.copyfile(ROOT / name, output / name)
    write_json(output / "settings.json", asdict(Settings()))
    store = LocalRegistry(output / "registry", name="bank-marketing-lesson10-demo")
    models = {}
    for slot in ["blue", "green"]:
        item = stage1["models"][slot]
        bundle = source.parent / "workspace" / item["bundle"]
        version = store.register(bundle / "package", item["package_manifest_sha256"])
        if version != item["version"]:
            raise ValueError("New registry version mismatch")
        registered = store.client.get_model_version(store.name, version)
        models[slot] = {
            **item,
            "bundle": str(bundle.resolve()),
            "release_packaging_run_id": registered.run_id,
            "release_experiment_id": store.client.get_run(registered.run_id).info.experiment_id,
        }
    store.challenger("1")
    initial = store.promote("1", expected=None, approved=True)
    store.challenger("2")
    write_json(output / "baseline-blue-alias.json", initial)
    manifest = {
        "schema_version": 1,
        "scope": "lesson10_stage4_synthetic",
        "release_id": "demo-" + uuid4().hex,
        "model_name": store.name,
        "models": models,
        "policy": POLICY,
        "security_accepted": False,
        "production": False,
        "registry_directory": "registry",
        "image": accepted["image_verification"],
        "network": previous["network"],
        "source_stage3": {"path": str(stage3_plan), "sha256": expected_sha256},
        "source_stage1": accepted["stage1"],
        "git_sha": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "files": {p.name: file_sha256(p) for p in output.iterdir() if p.is_file()},
        "synthetic_source": "scripts.promotion_data.records; 200 unique feature vectors; no UCI",
    }
    write_json(output / "control/release.json", manifest)
    manifest_sha = file_sha256(output / "control/release.json")
    atomic_json(
        output / "control/route.json",
        {
            "release_id": manifest["release_id"],
            "manifest_sha256": manifest_sha,
            "generation": 0,
            "slot": "blue",
            "version": "1",
            "phase": "active",
            "valid_until": None,
        },
    )
    env = {
        "BANK_SHADOW_IMAGE": previous["image"],
        "BANK_SHADOW_NETWORK": previous["network"],
        "BANK_SHADOW_CODE": str(output / "shadow_router.py"),
        "BANK_SHADOW_SETTINGS": str(output / "settings.json"),
        "BANK_SHADOW_PROBE": str(output / "promotion_probe.py"),
        "BANK_RELEASE_DATA": str(output / "promotion_data.py"),
        "BANK_RELEASE_READER": str(output / "promotion_state.py"),
        "BANK_RELEASE_FACTORY": str(output / "promotion_router.py"),
        "BANK_RELEASE_CONTROL": str(output / "control"),
        "BANK_RELEASE_ID": manifest["release_id"],
        "BANK_RELEASE_SHA256": manifest_sha,
    }
    runtime = Demo(
        output, "bank-l10s4-" + uuid4().hex[:12], env, output / "compose.demo.promotion.yaml"
    )
    endpoint = os.environ.get("DOCKER_HOST") or json.loads(
        runtime.command(
            "docker", "context", "inspect", "--format", "{{json .Endpoints.docker.Host}}"
        )
    )
    if not endpoint.startswith(("npipe://", "unix://")):
        raise ValueError("Only local Docker allowed")
    verify_slots(runtime, accepted)
    runtime.check_config()
    write_json(
        output / "runtime-plan.json",
        {"project": runtime.project, "environment": env, "manifest_sha256": manifest_sha},
    )
    return runtime, store, manifest, ReleaseIO(runtime, accepted)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage3-plan", type=Path, required=True)
    parser.add_argument("--stage3-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        parser.error("Explicit --execute required for this local synthetic promotion")
    runtime, store, manifest, io = prepare(args.stage3_plan, args.stage3_sha256, args.output)
    runtime.compose("up", "--detach", "--no-build", "--pull", "never", "release-router")
    io.preflight(manifest)
    io.confirm("1")
    chunks = []
    for batch in range(10):
        runtime.environment["BANK_PROMOTION_BATCH"] = str(batch)
        chunk = io.probe("shadow")
        write_json(runtime.directory / f"shadow-batch-{batch:02d}.json", chunk)
        chunks.append(chunk)
    keys = {k for chunk in chunks for k in chunk["delta_counts"]}
    proof = {
        "observations": [row for chunk in chunks for row in chunk["observations"]],
        "delta_counts": {k: sum(c["delta_counts"].get(k, 0) for c in chunks) for k in keys},
        "queue_depth": chunks[-1]["queue_depth"],
        "shadow_inflight": chunks[-1]["shadow_inflight"],
        "session_counts": chunks[-1]["session_counts"],
    }
    proof.update(
        release_id=manifest["release_id"],
        manifest_sha256=runtime.environment["BANK_RELEASE_SHA256"],
    )
    write_json(runtime.directory / "shadow.json", proof)
    controller = Controller(
        runtime.directory, runtime.environment["BANK_RELEASE_SHA256"], store, io
    )
    result = controller.promote(
        runtime.directory / "shadow.json",
        file_sha256(runtime.directory / "shadow.json"),
        expected_generation=0,
    )
    io.preflight(manifest)
    io.confirm("2")
    write_json(runtime.directory / "promotion-result.json", result)
    print(
        json.dumps(
            {
                "status": result["status"],
                "directory": str(runtime.directory),
                "release_id": manifest["release_id"],
                "project": runtime.project,
                "aliases": store.aliases(),
                "routing": controller.reader.snapshot(),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
