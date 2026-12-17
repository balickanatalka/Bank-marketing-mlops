"""Run bounded local monitoring of an explicitly selected stage-4 synthetic release."""

import argparse
import json
import time
from pathlib import Path
from uuid import uuid4

from scripts.demo_lesson10 import load_session
from scripts.prepare_lesson10 import ROOT, artifact_base, file_sha256, read_json, write_json
from scripts.promote_lesson10 import Controller
from scripts.rollback_lesson10 import RollbackPolicy, Watchdog
from scripts.run_promotion_demo import ReleaseIO
from scripts.run_shadow_demo import Demo
from src.registry import LocalRegistry


class RollbackIO(ReleaseIO):
    """Drain current work without rejecting historical errors that caused the rollback."""

    def blue_ready(self):
        # A failed GREEN must not prevent inspection of the previous image/slot.
        identifiers = self.runtime.command(
            "docker",
            "ps",
            "--all",
            "--quiet",
            "--filter",
            "label=com.docker.compose.project=" + self.accepted["project"],
            "--filter",
            "label=bank_marketing.slot=blue",
        ).split()
        if len(identifiers) != 1:
            raise ValueError("Exactly one accepted BLUE container required")
        current = json.loads(self.runtime.command("docker", "inspect", identifiers[0]))[0]
        if (
            current["Image"] != self.accepted["local_image_id"]
            or current["Image"] != self.runtime.environment["BANK_SHADOW_IMAGE"]
            or current["Config"]["User"] != "10001:10001"
            or not current["HostConfig"]["ReadonlyRootfs"]
            or current["HostConfig"].get("PortBindings")
            or set(current["NetworkSettings"]["Networks"])
            != {self.runtime.environment["BANK_SHADOW_NETWORK"]}
            or any(m["RW"] for m in current["Mounts"] if m["Type"] == "bind")
        ):
            raise ValueError("BLUE image/isolation mismatch")
        super().blue_ready()

    def quiesce(self):
        result = self.probe("quiesce")
        if any(result[key] != 0 for key in ("queue_depth", "shadow_inflight", "active_clients")):
            raise ValueError("Router has pending work")
        return result


def load_controller(directory, manifest_sha256, runtime_sha256):
    """Require independent anchors for both immutable release and executable runtime plan."""
    directory = directory.resolve()
    if not directory.is_relative_to(artifact_base()):
        raise ValueError("Release outside isolated artifacts")
    if file_sha256(directory / "control/release.json") != manifest_sha256:
        raise ValueError("Release anchor mismatch")
    if file_sha256(directory / "runtime-plan.json") != runtime_sha256:
        raise ValueError("Runtime plan anchor mismatch")
    manifest = read_json(directory / "control/release.json")
    source = manifest["source_stage3"]
    if file_sha256(Path(source["path"])) != source["sha256"]:
        raise ValueError("Stage-3 anchor mismatch")
    previous = read_json(Path(source["path"]))
    accepted = load_session(Path(previous["stage2_plan"]), previous["stage2_sha256"]).plan
    plan = read_json(directory / "runtime-plan.json")
    if plan["manifest_sha256"] != manifest_sha256:
        raise ValueError("Runtime references a different release")
    runtime = Demo(
        directory, plan["project"], plan["environment"], directory / "compose.demo.promotion.yaml"
    )
    if (directory / "registry").resolve() != directory / "registry":
        raise ValueError("Registry cannot traverse symlinks")
    store = LocalRegistry(directory / "registry", name=manifest["model_name"])
    controller = Controller(directory, manifest_sha256, store, RollbackIO(runtime, accepted))
    controller.identity(("blue",))
    return controller


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", required=True, type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--runtime-sha256", required=True)
    parser.add_argument("--policy", type=Path, default=ROOT / "configs/lesson10_rollback.yaml")
    parser.add_argument("--max-probes", type=int, default=30)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute or not 1 <= args.max_probes <= 10000:
        parser.error("Explicit --execute and 1..10000 probes required")
    policy_sha256 = file_sha256(args.policy)
    policy = RollbackPolicy.load(args.policy)
    if file_sha256(args.policy) != policy_sha256:
        raise ValueError("Policy changed while loading")
    implementation_sha256 = {
        name: file_sha256(ROOT / "scripts" / name)
        for name in ("rollback_lesson10.py", "watch_lesson10.py")
    }
    controller = load_controller(args.release, args.manifest_sha256, args.runtime_sha256)
    watchdog = Watchdog(controller, policy)
    if args.resume:
        result = watchdog.resume()
    else:
        for index in range(args.max_probes):
            result = watchdog.sample()
            if result["status"] == "rolled_back":
                break
            if index + 1 < args.max_probes:
                time.sleep(policy.probe_interval_seconds)
    result["implementation_sha256"] = implementation_sha256
    result["policy_sha256"] = policy_sha256
    write_json(controller.directory / ("watchdog-" + uuid4().hex + ".json"), result)
    print(json.dumps(result, indent=2))
    if result["status"] == "observing":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
