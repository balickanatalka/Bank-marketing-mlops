"""Attach a stage-3 router without replacing the verified stage-2 API containers."""

import argparse
import copy
import json
import os
import shutil
import subprocess
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4

from scripts.demo_lesson10 import load_session
from scripts.prepare_lesson10 import ROOT, artifact_base, file_sha256, verify, write_json
from scripts.shadow_router import Settings

SCOPE = "lesson10_stage3"
CASES = {
    "green_unavailable",
    "green_error",
    "green_timeout",
    "green_version",
    "blue_unavailable",
    "blue_version",
    "blue_timeout",
    "shadow_overload",
    "blue_overload",
}


class Demo:
    """Own only a new stage-3 project; all output files are append-only evidence."""

    def __init__(self, directory, project, environment, compose):
        self.directory, self.project = directory, project
        self.environment, self.compose_file = environment, compose
        self.number = len(list(directory.glob("command-*.json")))

    def command(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("BANK_SHADOW_")}
        env.update(self.environment)
        result = subprocess.run(
            args, cwd=ROOT, env=env, capture_output=True, text=True, timeout=120
        )
        self.number += 1
        prefix = self.directory / f"command-{self.number:04d}"
        write_json(prefix.with_suffix(".json"), {"command": args, "exit_code": result.returncode})
        for suffix, content in [("stdout.log", result.stdout), ("stderr.log", result.stderr)]:
            with prefix.with_suffix("." + suffix).open("x", encoding="utf-8") as stream:
                stream.write(content)
        if result.returncode:
            raise RuntimeError(f"Command failed; inspect {prefix.name} evidence")
        return result.stdout

    def compose(self, *args):
        return self.command(
            "docker",
            "compose",
            "--profile",
            "tools",
            "--project-name",
            self.project,
            "--file",
            str(self.compose_file),
            *args,
        )

    def check_config(self):
        config = json.loads(self.compose("config", "--format", "json"))
        for item in config["services"].values():
            if (
                item["image"] != self.environment["BANK_SHADOW_IMAGE"]
                or item.get("pull_policy") != "never"
                or item.get("ports")
                or item.get("build")
                or item.get("user") != "10001:10001"
                or item.get("read_only") is not True
                or item.get("privileged")
                or item.get("cap_add")
                or item.get("network_mode")
                or item.get("pid")
                or item.get("devices")
                or set(item.get("networks", {})) != {"demo"}
                or "ALL" not in item.get("cap_drop", [])
                or "no-new-privileges:true" not in item.get("security_opt", [])
            ):
                raise ValueError("Unsafe runtime configuration")
            for mount in item.get("volumes", []):
                if (
                    mount.get("type") != "bind"
                    or mount.get("read_only") is not True
                    or mount["bind"].get("create_host_path") is not False
                    or not Path(mount["source"]).is_file()
                    and not Path(mount["source"]).is_dir()
                    or not Path(mount["source"]).resolve().is_relative_to(artifact_base())
                    or "docker.sock" in mount["source"]
                ):
                    raise ValueError("Unexpected writable/external input mount")
        write_json(self.directory / "compose.resolved.json", config)
        return config

    def probe(self, case):
        self.environment["BANK_SHADOW_CASE"] = case
        result = json.loads(self.compose("run", "--rm", "--no-deps", "--pull", "never", "probe"))
        write_json(self.directory / "http-result.json", result)
        return result

    def close(self):
        ids = self.compose("ps", "--all", "--quiet").split()
        if ids:
            for item in json.loads(self.command("docker", "inspect", *ids)):
                labels = item["Config"]["Labels"]
                if (
                    labels.get("com.docker.compose.project") != self.project
                    or labels.get("bank_marketing.demo_scope") != SCOPE
                ):
                    raise ValueError("Refusing to remove another project")
        self.compose("down", "--timeout", "3")


def snapshot(output, image, network, settings):
    """Freeze only required code/config files; never mount the repository or dependencies."""
    output = output.resolve()
    if output == artifact_base() or not output.is_relative_to(artifact_base()):
        raise ValueError("Output outside isolated artifacts")
    if any((p / "evidence.json").exists() for p in [output.parent, *output.parents]):
        raise ValueError("Cannot write inside prepared model evidence")
    output.mkdir(parents=True, exist_ok=False)
    for name in ["shadow_router.py", "probe_shadow_demo.py", "shadow_fault_backend.py"]:
        shutil.copyfile(ROOT / "scripts" / name, output / name)
    shutil.copyfile(ROOT / "compose.demo.shadow.yaml", output / "compose.demo.shadow.yaml")
    write_json(output / "settings.json", asdict(settings))
    env = {
        "BANK_SHADOW_IMAGE": image,
        "BANK_SHADOW_NETWORK": network,
        "BANK_SHADOW_CODE": str(output / "shadow_router.py"),
        "BANK_SHADOW_SETTINGS": str(output / "settings.json"),
        "BANK_SHADOW_PROBE": str(output / "probe_shadow_demo.py"),
    }
    return Demo(output, "bank-l10s3-" + uuid4().hex[:12], env, output / "compose.demo.shadow.yaml")


def verify_slots(demo, plan):
    """Read existing containers/network directly; append nothing to stage-2 evidence."""
    image = demo.environment["BANK_SHADOW_IMAGE"]
    actual_image = json.loads(demo.command("docker", "image", "inspect", image))[0]
    if actual_image["Id"] != image or actual_image["Config"]["User"] != "10001:10001":
        raise ValueError("Local image identity mismatch")
    items = [
        json.loads(line)
        for line in demo.command(
            "docker",
            "ps",
            "--all",
            "--filter",
            "label=com.docker.compose.project=" + plan["project"],
            "--format",
            "json",
        ).splitlines()
    ]
    ids = [item["ID"] for item in items]
    containers = json.loads(demo.command("docker", "inspect", *ids))
    slots = {}
    for item in containers:
        slot = item["Config"]["Labels"].get("bank_marketing.slot")
        if slot not in {"blue", "green"}:
            continue
        if (
            item["Image"] != image
            or item["State"]["Health"]["Status"] != "healthy"
            or item["HostConfig"].get("PortBindings")
            or not item["HostConfig"]["ReadonlyRootfs"]
            or item["Config"]["User"] != "10001:10001"
            or set(item["NetworkSettings"]["Networks"]) != {demo.environment["BANK_SHADOW_NETWORK"]}
        ):
            raise ValueError("Existing slot identity/isolation failure")
        slots[slot] = item["Id"]
    if set(slots) != {"blue", "green"}:
        raise ValueError("Both accepted slots required")
    network = json.loads(
        demo.command("docker", "network", "inspect", demo.environment["BANK_SHADOW_NETWORK"])
    )[0]
    if (
        not network["Internal"]
        or network["Labels"]["com.docker.compose.project"] != plan["project"]
    ):
        raise ValueError("Stage-2 network mismatch")
    previous = demo.directory / "accepted-slots.json"
    if previous.exists():
        if json.loads(previous.read_text()) != slots:
            raise ValueError("Accepted API container identities changed")
        write_json(demo.directory / ("accepted-slots-after-" + uuid4().hex[:8] + ".json"), slots)
    else:
        write_json(previous, slots)
    return slots


def start(stage2_plan, stage2_sha256, output):
    """Attach just the router to verified slots; never run compose up on their services."""
    accepted = load_session(stage2_plan, stage2_sha256).plan
    verify(Path(accepted["stage1"]["evidence"]), accepted["stage1"]["sha256"])
    network = accepted["project"] + "_demo"
    demo = snapshot(output, accepted["local_image_id"], network, Settings())
    endpoint = os.environ.get("DOCKER_HOST") or json.loads(
        demo.command("docker", "context", "inspect", "--format", "{{json .Endpoints.docker.Host}}")
    )
    if not endpoint.startswith(("npipe://", "unix://")):
        raise ValueError("Only a local Docker engine is allowed")
    verify_slots(demo, accepted)
    demo.check_config()
    original = json.loads((stage2_plan.parent / "compose.resolved.json").read_text())
    write_json(
        demo.directory / "stage2-services.json",
        {slot: original["services"][slot] for slot in ["blue", "green"]},
    )
    write_json(
        demo.directory / "plan.json",
        {
            "scope": SCOPE,
            "project": demo.project,
            "active_slot": "blue",
            "stage2_plan": str(stage2_plan.resolve()),
            "stage2_sha256": stage2_sha256,
            "image": accepted["local_image_id"],
            "network": network,
            "environment": demo.environment,
            "security_accepted": False,
            "files": {
                p.name: file_sha256(p)
                for p in demo.directory.iterdir()
                if p.suffix in {".py", ".yaml"} or p.name == "settings.json"
            },
        },
    )
    demo.compose("up", "--detach", "--no-build", "--pull", "never", "router")
    return demo, accepted


def fault_case(parent, accepted, case):
    """Use new projects for faults; leave accepted API containers untouched."""
    if case not in CASES:
        raise ValueError("Unknown static fault scenario")
    settings = Settings(
        max_clients=32 if case == "shadow_overload" else 2,
        shadow_workers=1,
        shadow_queue=1,
        blue_timeout=2.0 if case == "shadow_overload" else 0.4,
        green_timeout=0.25,
    )
    demo = snapshot(
        parent.directory / (case + "-" + uuid4().hex[:8]),
        accepted["local_image_id"],
        "unused",
        settings,
    )
    import yaml

    config = yaml.safe_load(demo.compose_file.read_text())
    config["networks"] = {"demo": {"internal": True}}
    original = json.loads((Path(parent.directory / "stage2-services.json")).read_text())
    for slot in ["blue", "green"]:
        config["services"][slot] = copy.deepcopy(original[slot])
        config["services"][slot]["labels"] = {"bank_marketing.demo_scope": SCOPE}
    slot = "blue" if case.startswith("blue_") else "green"
    mode = case.split("_", 1)[1] if case not in {"shadow_overload", "blue_overload"} else "timeout"
    target = config["services"][slot]
    target["healthcheck"] = {"disable": True}
    target["volumes"] = [
        {
            "type": "bind",
            "source": str(demo.directory / "shadow_fault_backend.py"),
            "target": "/fixture/shadow_fault_backend.py",
            "read_only": True,
            "bind": {"create_host_path": False},
        }
    ]
    target["environment"] = {"PYTHONPATH": "/app:/fixture", "FAULT_SLOT": slot, "FAULT_MODE": mode}
    target["entrypoint"] = (
        ["python", "-c", "import time; time.sleep(300)"]
        if mode == "unavailable"
        else [
            "python",
            "-m",
            "uvicorn",
            "shadow_fault_backend:create_app",
            "--factory",
            "--app-dir",
            "/fixture",
            "--host",
            "0.0.0.0",
            "--port",
            "8000",
            "--no-access-log",
        ]
    )
    demo.compose_file = demo.directory / "fault-compose.json"
    write_json(demo.compose_file, config)
    demo.check_config()
    try:
        demo.compose("up", "--detach", "--no-build", "--pull", "never", "blue", "green", "router")
        return demo.probe(case)
    finally:
        demo.command(
            "docker",
            "compose",
            "--project-name",
            demo.project,
            "--file",
            str(demo.compose_file),
            "logs",
            "--no-color",
        )
        demo.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage2-plan", type=Path, required=True)
    parser.add_argument("--stage2-sha256", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    demo, _ = start(args.stage2_plan, args.stage2_sha256, args.output)
    result = demo.probe("positive")
    print(
        json.dumps(
            {"status": result["status"], "project": demo.project, "directory": str(demo.directory)}
        )
    )


if __name__ == "__main__":
    main()
