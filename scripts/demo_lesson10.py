"""Run lesson-10 stage 2 on an existing verified image; never build, pull or route traffic."""

import argparse
import copy
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from uuid import uuid4

from scripts.prepare_lesson10 import (
    ROOT,
    artifact_base,
    contained,
    file_sha256,
    read_json,
    verify,
    write_json,
)
from scripts.verify_image_evidence import verify_image

SCOPE = "lesson10_stage2_isolated_slots"
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
PROJECT = re.compile(r"bank-l10s2-[0-9a-f]{12}")


def validate_compose(
    config: dict, image: str, bundles: dict[str, Path], probe_script: Path
) -> None:
    """Reject builds, exposed ports, writable inputs, root and unexpected services/networks."""
    if set(config["services"]) != {"blue", "green", "probe"}:
        raise ValueError("Unexpected demo services")
    if (
        set(config["networks"]) != {"demo"}
        or config["networks"]["demo"].get("internal") is not True
    ):
        raise ValueError("Demo requires a single internal network")
    for name, service in config["services"].items():
        if (
            service.get("image") != image
            or service.get("pull_policy") != "never"
            or "build" in service
            or service.get("ports")
            or service.get("user") != "10001:10001"
            or service.get("read_only") is not True
            or set(service.get("networks", {})) != {"demo"}
            or service.get("privileged")
            or service.get("network_mode")
            or service.get("pid")
            or service.get("devices")
            or service.get("cap_add")
            or service.get("depends_on")
        ):
            raise ValueError("Unsafe demo runtime configuration")
        if "ALL" not in service.get("cap_drop", []) or "no-new-privileges:true" not in service.get(
            "security_opt", []
        ):
            raise ValueError("Missing runtime restrictions")
        expected_targets = (
            {"/probe.py", "/models/blue", "/models/green"} if name == "probe" else {"/model"}
        )
        volumes = service.get("volumes", [])
        if (
            len(volumes) != len(expected_targets)
            or {v["target"] for v in volumes} != expected_targets
        ):
            raise ValueError("Unexpected mounts; Docker socket is forbidden")
        for volume in volumes:
            if (
                volume.get("type") != "bind"
                or volume.get("read_only") is not True
                or volume.get("bind", {}).get("create_host_path") is not False
            ):
                raise ValueError("Demo inputs must be existing read-only binds")
        if name in {"blue", "green"}:
            if Path(volumes[0]["source"]).resolve() != bundles[name].resolve():
                raise ValueError("Slot mounted an unexpected bundle")
            if service.get("command") or service.get("entrypoint"):
                raise ValueError("Slots must reuse the image's existing FastAPI command")
        else:
            sources = {v["target"]: Path(v["source"]).resolve() for v in volumes}
            expected_sources = {
                "/probe.py": probe_script.resolve(),
                **{f"/models/{slot}": path.resolve() for slot, path in bundles.items()},
            }
            if sources != expected_sources or service.get("entrypoint") != ["python", "/probe.py"]:
                raise ValueError("Unexpected internal client or model mounts")


class Slots:
    """Own one unique Compose project and append evidence for every Docker command."""

    def __init__(self, directory: Path, plan: dict):
        self.directory = directory.resolve()
        self.plan = plan
        self.project = plan["project"]
        if not PROJECT.fullmatch(self.project):
            raise ValueError("Invalid isolated project name")
        self.command_number = len(list(self.directory.glob("command-*.json")))

    def command(
        self, arguments: list[str], *, probe: dict | None = None, timeout: int = 150
    ) -> str:
        """Capture command output; a Docker error never triggers a build/pull fallback."""
        env = {k: v for k, v in os.environ.items() if not k.startswith("BANK_DEMO_")}
        env.update(self.plan["environment"])
        env["BANK_DEMO_PROBE"] = json.dumps(probe or {})
        started = time.monotonic()
        result = subprocess.run(
            arguments, cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout
        )
        self.command_number += 1
        label = f"command-{self.command_number:04d}"
        write_json(
            self.directory / f"{label}.json",
            {
                "command": arguments,
                "exit_code": result.returncode,
                "duration_seconds": round(time.monotonic() - started, 3),
            },
        )
        (self.directory / f"{label}.stdout.log").write_text(result.stdout, encoding="utf-8")
        (self.directory / f"{label}.stderr.log").write_text(result.stderr, encoding="utf-8")
        if result.returncode:
            raise RuntimeError(f"Docker command failed ({result.returncode}); inspect {label} logs")
        return result.stdout

    def compose(self, *arguments: str, probe: dict | None = None) -> str:
        """Use only the frozen demo Compose file and this object's project name."""
        return self.command(
            [
                "docker",
                "compose",
                "--profile",
                "tools",
                "--project-name",
                self.project,
                "--file",
                str(self.directory / "compose.demo.yaml"),
                *arguments,
            ],
            probe=probe,
        )

    def probe(self, models: dict | None = None, *, wait_seconds: int = 90) -> dict:
        """Call both backends from an ephemeral client on the private demo network."""
        payload = {
            "mode": "http",
            "request": self.plan["request"],
            "models": models or self.plan["expected_http"],
            "wait_seconds": wait_seconds,
        }
        return json.loads(
            self.compose("run", "--rm", "--no-deps", "--pull", "never", "probe", probe=payload)
        )

    def inspect(self) -> dict:
        """Prove actual image, mounts, non-root runtime and network isolation."""
        result = {}
        for slot in ("blue", "green"):
            identifier = self.compose("ps", "--all", "--quiet", slot).strip()
            if not identifier:
                raise ValueError("Missing demo container")
            item = json.loads(self.command(["docker", "inspect", identifier]))[0]
            host = item["HostConfig"]
            networks = item["NetworkSettings"]["Networks"]
            if (
                item["Image"] != self.plan["local_image_id"]
                or item["Config"]["User"] != "10001:10001"
                or not host["ReadonlyRootfs"]
                or host.get("PortBindings")
                or any(item["NetworkSettings"].get("Ports", {}).values())
                or len(networks) != 1
                or item["Config"]["Labels"].get("com.docker.compose.project") != self.project
                or host.get("Privileged")
                or "ALL" not in host.get("CapDrop", [])
                or "no-new-privileges:true" not in host.get("SecurityOpt", [])
                or any(
                    m["Type"] == "bind"
                    and (m["RW"] or m["Destination"] != "/model")
                    or m["Type"] not in {"bind", "tmpfs"}
                    or m["Type"] == "tmpfs"
                    and m["Destination"] != "/tmp"
                    for m in item["Mounts"]
                )
            ):
                raise ValueError("Running container isolation/identity failure")
            network = next(iter(networks))
            info = json.loads(self.command(["docker", "network", "inspect", network]))[0]
            if (
                not info["Internal"]
                or info["Labels"].get("com.docker.compose.project") != self.project
            ):
                raise ValueError("Demo network is not isolated")
            result[slot] = {
                "container_id": identifier,
                "image_id": item["Image"],
                "user": item["Config"]["User"],
                "running": item["State"]["Running"],
                "health": item["State"].get("Health", {}).get("Status"),
                "network": network,
                "internal_network": True,
                "published_ports": {},
                "mounts": [
                    {"target": m["Destination"], "read_only": not m["RW"]} for m in item["Mounts"]
                ],
            }
        return result

    def stop(self, slot: str) -> None:
        """Stop only a named slot in this project for an explicit failure test."""
        if slot not in {"blue", "green"}:
            raise ValueError("Unknown slot")
        self.compose("stop", "--timeout", "3", slot)

    def restart(self, slot: str) -> None:
        """Start the same stopped container/model; this is not a version rollback."""
        if slot not in {"blue", "green"}:
            raise ValueError("Unknown slot")
        self.compose("start", slot)

    def close(self) -> None:
        """Remove only this explicitly identified demo project, retaining all evidence."""
        identifiers = self.compose("ps", "--all", "--quiet").split()
        if identifiers:
            containers = json.loads(self.command(["docker", "inspect", *identifiers]))
            for item in containers:
                labels = item["Config"]["Labels"]
                if (
                    labels.get("com.docker.compose.project") != self.project
                    or labels.get("bank_marketing.demo_scope") != "lesson10_stage2"
                ):
                    raise ValueError("Refusing to remove resources outside this demo project")
        self.compose("down", "--timeout", "3")


def make_plan(directory: Path, models: dict, stage1: dict, image: str) -> dict:
    """Describe an unstarted project with immutable inputs and fixed backend identities."""
    from src.serving_contract import example_request

    project = "bank-l10s2-" + uuid4().hex[:12]
    probe_script = directory / "probe_lesson10_slots.py"
    shutil.copyfile(ROOT / "scripts/probe_lesson10_slots.py", probe_script)
    shutil.copyfile(ROOT / "compose.demo.yaml", directory / "compose.demo.yaml")
    environment = {
        "BANK_DEMO_IMAGE_ID": image,
        "BANK_DEMO_PROBE_SCRIPT": str(probe_script),
    }
    for slot, item in models.items():
        environment[f"BANK_DEMO_{slot.upper()}_BUNDLE"] = str(item["bundle"])
        environment[f"BANK_DEMO_{slot.upper()}_RECEIPT"] = item["receipt_sha256"]
    return {
        "schema_version": 1,
        "scope": SCOPE,
        "project": project,
        "environment": environment,
        "models": {k: {**v, "bundle": str(v["bundle"])} for k, v in models.items()},
        "stage1": stage1,
        "request": example_request(),
        "security_accepted": False,
        "router_started": False,
        "aliases_changed": False,
        "compose_sha256": file_sha256(directory / "compose.demo.yaml"),
        "probe_sha256": file_sha256(probe_script),
    }


def start(
    evidence: Path, expected_sha256: str, image_archive: Path, image_index: str, output: Path
) -> Slots:
    """Verify stage-1 inputs and local OCI bytes before starting two private API slots."""
    if not DIGEST.fullmatch(image_index):
        raise ValueError("Use an immutable SHA-256 image index, never a tag")
    verify(evidence, expected_sha256)
    evidence = evidence.resolve()
    stage1 = read_json(evidence)
    workspace = evidence.parent / "workspace"
    output = output.resolve()
    if output == artifact_base() or not output.is_relative_to(artifact_base()):
        raise ValueError("Stage-2 outputs must remain under artifacts/lesson10")
    if any(
        (p / "evidence.json").exists()
        for p in [output.parent, *output.parent.parents]
        if p.is_relative_to(artifact_base())
    ):
        raise ValueError("Cannot write inside an existing prepared run")
    output.mkdir(parents=True, exist_ok=False)
    verified_image = verify_image(image_archive.resolve(), image_index)
    models = {
        slot: {**item, "bundle": contained(workspace, item["bundle"])}
        for slot, item in stage1["models"].items()
    }
    if {slot: item["version"] for slot, item in models.items()} != {"blue": "1", "green": "2"}:
        raise ValueError("Stage 2 requires blue version 1 and green version 2")
    plan = make_plan(
        output, models, {"evidence": str(evidence), "sha256": expected_sha256}, image_index
    )
    session = Slots(output, plan)
    host = json.loads(
        session.command(
            ["docker", "context", "inspect", "--format", "{{json .Endpoints.docker.Host}}"]
        )
    )
    endpoint = os.environ.get("DOCKER_HOST", host)
    if not endpoint.startswith(("npipe://", "unix://")):
        raise ValueError("Only a local Docker engine is allowed")
    image = json.loads(session.command(["docker", "image", "inspect", image_index]))[0]
    identities = {verified_image["image_index_digest"], verified_image["config_digest"]}
    if (
        image["Id"] not in identities
        or image["Config"]["User"] != "10001:10001"
        or "src.serving:create_app" not in image["Config"].get("Cmd", [])
    ):
        raise ValueError("Local image does not match the verified application image")
    if session.command(
        [
            "docker",
            "ps",
            "--all",
            "--quiet",
            "--filter",
            f"label=com.docker.compose.project={session.project}",
        ]
    ).strip():
        raise ValueError("Refusing to reuse an existing Compose project")
    plan["local_image_id"] = image["Id"]
    plan["image_verification"] = verified_image
    rendered = json.loads(session.compose("config", "--format", "json"))
    validate_compose(
        rendered,
        image_index,
        {k: v["bundle"] for k, v in models.items()},
        output / "probe_lesson10_slots.py",
    )
    write_json(output / "compose.resolved.json", rendered)
    compatibility = json.loads(
        session.compose(
            "run",
            "--rm",
            "--no-deps",
            "--pull",
            "never",
            "probe",
            probe={
                "mode": "compatibility",
                "models": plan["models"],
                "request": plan["request"],
                "dataset_sha256": stage1["dataset"]["sha256"],
            },
        )
    )
    plan["expected_http"] = compatibility["models"]
    write_json(output / "compatibility.json", compatibility)
    write_json(output / "plan.json", plan)
    session.compose("up", "--detach", "--no-build", "--pull", "never", "blue", "green")
    check = session.probe()
    inspection = session.inspect()
    write_json(
        output / "started.json", {"status": "PASS", "probe": check, "containers": inspection}
    )
    return session


def unavailable_case(session: Slots, slot: str) -> dict:
    """Prove one stopped API cannot stop its peer; restart only the same version."""
    expected = copy.deepcopy(session.plan["expected_http"])
    expected[slot]["unavailable"] = True
    session.stop(slot)
    try:
        result = session.probe(expected, wait_seconds=0)
    finally:
        session.restart(slot)
    recovered = session.probe()
    return {"status": "PASS", "during_failure": result, "same_version_restarted": recovered}


def bad_bundle_case(session: Slots, slot: str, fault: str) -> dict:
    """Inject only quarantined input faults; the API's integrity checks stay enabled."""
    if slot not in {"blue", "green"} or fault not in {"missing", "corrupt"}:
        raise ValueError("Unsupported bundle fault")
    output = session.directory / (f"fault-{slot}-{fault}-" + uuid4().hex[:8])
    output.mkdir()
    models = copy.deepcopy(session.plan["models"])
    for item in models.values():
        item["bundle"] = Path(item["bundle"])
    quarantined = output / "quarantined-bundle"
    if fault == "missing":
        quarantined.mkdir()
    else:
        shutil.copytree(models[slot]["bundle"], quarantined)
        model = quarantined / "package/model/model.skops"
        model.write_bytes(model.read_bytes() + b"\nCORRUPTED")
    models[slot]["bundle"] = quarantined
    plan = make_plan(
        output, models, session.plan["stage1"], session.plan["environment"]["BANK_DEMO_IMAGE_ID"]
    )
    plan["local_image_id"] = session.plan["local_image_id"]
    plan["expected_http"] = copy.deepcopy(session.plan["expected_http"])
    plan["expected_http"][slot]["ready_status"] = 503
    case = Slots(output, plan)
    rendered = json.loads(case.compose("config", "--format", "json"))
    validate_compose(
        rendered,
        plan["environment"]["BANK_DEMO_IMAGE_ID"],
        {k: v["bundle"] for k, v in models.items()},
        output / "probe_lesson10_slots.py",
    )
    write_json(output / "compose.resolved.json", rendered)
    try:
        case.compose("up", "--detach", "--no-build", "--pull", "never", "blue", "green")
        result = case.probe()
        write_json(output / "expected-rejection.json", result)
        return {"status": "PASS", "slot": slot, "fault": fault, "probe": result}
    finally:
        case.close()


def load_session(path: Path, expected_sha256: str) -> Slots:
    """Reopen an explicitly anchored local plan without starting or changing an API."""
    path = path.resolve()
    if not path.is_relative_to(artifact_base()) or file_sha256(path) != expected_sha256:
        raise ValueError("Session plan integrity failure")
    plan = read_json(path)
    if plan["scope"] != SCOPE or plan["security_accepted"] is not False:
        raise ValueError("Invalid stage-2 session scope")
    if (
        file_sha256(path.parent / "compose.demo.yaml") != plan["compose_sha256"]
        or file_sha256(path.parent / "probe_lesson10_slots.py") != plan["probe_sha256"]
    ):
        raise ValueError("Frozen Compose/client integrity failure")
    return Slots(path.parent, plan)


def main() -> None:
    """Start slots or explicitly check/stop a previously recorded demo session."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--expected-sha256")
    parser.add_argument("--image-archive", type=Path)
    parser.add_argument("--image-index")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check-session", type=Path)
    parser.add_argument("--stop-session", type=Path)
    parser.add_argument("--session-sha256")
    args = parser.parse_args()
    if args.check_session or args.stop_session:
        if not args.session_sha256 or (args.check_session and args.stop_session):
            parser.error("Choose check or stop and supply --session-sha256")
        session = load_session(args.check_session or args.stop_session, args.session_sha256)
        if args.stop_session:
            session.close()
            print(json.dumps({"status": "STOPPED", "project": session.project}))
        else:
            print(json.dumps({"probe": session.probe(), "containers": session.inspect()}, indent=2))
        return
    if not all(
        (args.evidence, args.expected_sha256, args.image_archive, args.image_index, args.output)
    ):
        parser.error(
            "Supply evidence, expected SHA-256, existing image archive/index and new output"
        )
    session = start(
        args.evidence, args.expected_sha256, args.image_archive, args.image_index, args.output
    )
    print(
        json.dumps(
            {
                "status": "PASS",
                "project": session.project,
                "plan": str(session.directory / "plan.json"),
                "plan_sha256": file_sha256(session.directory / "plan.json"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
