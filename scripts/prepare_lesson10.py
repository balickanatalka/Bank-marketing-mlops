"""Prepare and verify two synthetic model versions in an isolated lesson-10 workspace."""

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import traceback
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SCOPE = "lesson10_stage1_synthetic_only"
MODEL_NAME = "bank-marketing-lesson10-demo"
SLOTS = {"blue": "logistic", "green": "logistic_balanced"}


def file_sha256(path: Path) -> str:
    """Hash bytes without parsing or loading a model."""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: dict | list) -> None:
    """Create a new evidence file; existing evidence is never overwritten."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def contained(parent: Path, relative: str) -> Path:
    """Reject absolute paths, traversal and symlink escapes before opening artifacts."""
    path = Path(relative)
    target = (parent / path).resolve()
    if path.is_absolute() or ".." in path.parts or not target.is_relative_to(parent.resolve()):
        raise ValueError("Artifact path must remain inside its workspace")
    return target


def artifact_base() -> Path:
    """Keep the literal lesson-10 root from resolving into a historical directory."""
    base = ROOT / "artifacts/lesson10"
    if base.resolve() != base:
        raise ValueError("Lesson-10 root cannot traverse symlinks")
    return base


def fingerprint(directory: Path) -> dict[str, str]:
    """Hash the exact workspace file set, including both new SQLite databases."""
    result = {}
    for path in sorted(directory.rglob("*")):
        if path.is_symlink():
            raise ValueError("Workspace symlinks are forbidden")
        if path.is_file():
            result[path.relative_to(directory).as_posix()] = file_sha256(path)
    return result


def load_settings(path: Path) -> dict:
    """Validate the small stage-1 configuration before creating a workspace."""
    import yaml

    settings = yaml.safe_load(path.read_text(encoding="utf-8"))
    keys = {"schema_version", "seed", "blue_c", "green_c"}
    if not isinstance(settings, dict) or set(settings) != keys:
        raise ValueError("Invalid lesson-10 configuration keys")
    if type(settings["schema_version"]) is not int or settings["schema_version"] != 1:
        raise ValueError("Unsupported lesson-10 configuration schema")
    if type(settings["seed"]) is not int or not 0 <= settings["seed"] < 2**32:
        raise ValueError("Seed must be an unsigned 32-bit integer")
    for key in ("blue_c", "green_c"):
        value = settings[key]
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError("Model C must be finite and positive")
    if settings["blue_c"] == settings["green_c"]:
        raise ValueError("Blue and green must have different configurations")
    return settings


def synthetic_csv() -> bytes:
    """Reuse the deterministic CI generator; never read or download UCI records."""
    from scripts.ci_smoke import synthetic_fixture
    from src.data.validation import validate_dataframe

    frame = synthetic_fixture()
    validate_dataframe(frame, expected_rows=320)
    return frame.to_csv(sep=";", index=False, lineterminator="\n").encode("utf-8")


def copy_sources(workspace: Path, settings_path: Path) -> None:
    """Copy code and lockfiles only, excluding data, models, Git and private documents."""
    shutil.copytree(ROOT / "src", workspace / "src", ignore=shutil.ignore_patterns("__pycache__"))
    (workspace / "scripts").mkdir()
    for name in ("prepare_lesson10.py", "ci_smoke.py"):
        shutil.copyfile(ROOT / "scripts" / name, workspace / "scripts" / name)
    (workspace / "configs").mkdir()
    for name in ("config.yaml", "experiments.yaml"):
        shutil.copyfile(ROOT / "configs" / name, workspace / "configs" / name)
    shutil.copyfile(settings_path, workspace / "configs/lesson10.yaml")
    for name in ("uv.lock", "dvc.lock", "pyproject.toml", ".python-version"):
        shutil.copyfile(ROOT / name, workspace / name)


def install_worker_guard(source_root: Path) -> dict[str, list[str]]:
    """Block network and historical assets for this worker process only."""
    attempts: dict[str, list[str]] = {"network": [], "historical_access": []}
    forbidden = [source_root / name for name in ("data", "artifacts", "docs", "notebooks")]

    def audit(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname"}:
            attempts["network"].append(event)
            print(
                json.dumps(
                    {
                        "guard_event": event,
                        "callers": [
                            {"file": Path(f.filename).name, "line": f.lineno, "function": f.name}
                            for f in traceback.extract_stack(limit=10)[:-1]
                        ],
                    }
                ),
                flush=True,
            )
            raise PermissionError("Network access is forbidden during synthetic preparation")
        if event == "open" and isinstance(args[0], (str, bytes, os.PathLike)):
            target = Path(os.fsdecode(args[0])).resolve()
            if not target.is_relative_to(ROOT) and any(
                target.is_relative_to(path) for path in forbidden
            ):
                attempts["historical_access"].append(event)
                raise PermissionError("Historical assets are forbidden in this worker")

    sys.addaudithook(audit)
    return attempts


def create_inputs(settings: dict) -> dict:
    """Write a truthful synthetic manifest and effective configuration in the copy."""
    import yaml

    raw = synthetic_csv()
    (ROOT / "data").mkdir()
    (ROOT / "data/synthetic.csv").write_bytes(raw)
    manifest = {
        "scope": SCOPE,
        "source": "scripts.ci_smoke.synthetic_fixture",
        "license": "project-owned synthetic fixture; repository code terms apply",
        "sha256": hashlib.sha256(raw).hexdigest(),
        "size_bytes": len(raw),
        "rows": 320,
        "columns": 21,
        "delimiter": ";",
    }
    write_json(ROOT / "metadata/synthetic_manifest.json", manifest)
    config_path = ROOT / "configs/config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    config["seed"] = settings["seed"]
    config["data"].update(raw="data/synthetic.csv", manifest="metadata/synthetic_manifest.json")
    config_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    protocol_path = ROOT / "configs/experiments.yaml"
    protocol = yaml.safe_load(protocol_path.read_text(encoding="utf-8"))
    protocol["seed"] = settings["seed"]
    protocol["models"]["logistic"]["C"] = settings["blue_c"]
    protocol["models"]["logistic_balanced"]["C"] = settings["green_c"]
    protocol_path.write_text(yaml.safe_dump(protocol, sort_keys=False), encoding="utf-8")
    return manifest


def worker(source_root: Path) -> None:
    """Train/package/register in the copied ROOT; no services or aliases are started."""
    source_root = source_root.resolve()
    if ROOT.name != "workspace" or not ROOT.is_relative_to(source_root / "artifacts/lesson10"):
        raise ValueError("Worker requires a newly prepared lesson-10 workspace")
    attempts = install_worker_guard(source_root)
    from src.config import load_config
    from src.experiments import run_experiments, training_inputs
    from src.registry import LocalRegistry, package_existing
    from src.serving_bundle import export_bundle

    settings = load_settings(ROOT / "configs/lesson10.yaml")
    dataset = create_inputs(settings)
    # The existing loader sees a verified, already present CSV; the audit hook blocks fallback.
    config = load_config()
    _, validation, _ = training_inputs(config)
    batch = ROOT / "artifacts/lesson5/synthetic"
    run_experiments(output=batch, config=config)
    store = LocalRegistry(ROOT / "registry", name=MODEL_NAME)
    models = {}
    for slot, candidate in SLOTS.items():
        package = ROOT / "packages" / slot
        digest = package_existing(batch, candidate, package, validation)
        version = store.register(package, digest)
        gate = store.check(version)
        metadata = store.metadata(version)
        item = store.client.get_model_version(store.name, version)
        evidence = ROOT / f"{slot}.evidence.json"
        write_json(
            evidence,
            {
                "schema_version": 2,
                "paths_relative_to": "evidence_parent",
                "registry_directory": "registry",
                "model_name": store.name,
                "model_version": version,
                "packaging_run_id": item.run_id,
                "manifest_sha256": digest,
            },
        )
        receipt_hash = export_bundle(evidence, version, ROOT / "bundles" / slot)
        models[slot] = {
            "candidate": candidate,
            "version": version,
            "evidence": evidence.relative_to(ROOT).as_posix(),
            "bundle": f"bundles/{slot}",
            "receipt_sha256": receipt_hash,
            "package_manifest_sha256": digest,
            "source_model_sha256": metadata["source_model_sha256"],
            "source_run_id": metadata["source_run_id"],
            "packaging_run_id": item.run_id,
            "parameters": metadata["parameters"],
            "metrics": metadata["metrics"],
            "quality_gate": gate,
        }
    if store.aliases() or any(attempts.values()):
        write_json(
            ROOT / "guard-failure.json", {"blocked_attempts": attempts, "aliases": store.aliases()}
        )
        raise ValueError("Stage 1 must not change aliases or access network/historical assets")
    write_json(
        ROOT / "result.json",
        {"dataset": dataset, "models": models, "blocked_attempts": attempts, "aliases": {}},
    )


def prepare(output: Path | None = None, *, settings_path: Path | None = None) -> dict:
    """Create a fresh run under artifacts/lesson10 and return its external evidence hash."""
    settings_path = (settings_path or ROOT / "configs/lesson10.yaml").resolve()
    settings = load_settings(settings_path)
    base = artifact_base()
    output = output or base / (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid4().hex[:8]
    )
    output = output.resolve()
    if output == base or not output.is_relative_to(base):
        raise ValueError("Outputs must remain under artifacts/lesson10 in a new run directory")
    for parent in (output.parent, *output.parent.parents):
        if parent == base:
            break
        if (parent / "evidence.json").exists() or (parent / "workspace-manifest.json").exists():
            raise ValueError("Cannot create outputs inside an existing prepared run")
    output.mkdir(parents=True, exist_ok=False)
    workspace = output / "workspace"
    copy_sources(workspace, settings_path)
    state = {
        "git_sha": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "working_tree_dirty": bool(
            subprocess.check_output(
                ["git", "--no-optional-locks", "status", "--porcelain"], cwd=ROOT
            )
        ),
    }
    write_json(workspace / "source-state.json", state)
    env = os.environ.copy()
    for name in ("MLFLOW_TRACKING_URI", "MLFLOW_REGISTRY_URI"):
        env.pop(name, None)
    env.update(
        PYTHONPATH=str(workspace),
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
        MLFLOW_DISABLE_TELEMETRY="true",
        MLFLOW_DISABLE_AGENT_HINT="1",
        MPLBACKEND="Agg",
        MPLCONFIGDIR=str(workspace / "cache/matplotlib"),
        PROJEKT_SEED=str(settings["seed"]),
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
    )
    command = [
        sys.executable,
        "-B",
        "-m",
        "scripts.prepare_lesson10",
        "--worker-source-root",
        str(ROOT),
    ]
    with (output / "worker.log").open("xb") as log:
        result = subprocess.run(
            command, cwd=workspace, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=300
        )
    if result.returncode:
        write_json(
            output / "failure.json", {"status": "FAIL", "worker_exit_code": result.returncode}
        )
        raise RuntimeError(f"Synthetic preparation failed; inspect {output / 'worker.log'}")
    result = read_json(workspace / "result.json")
    write_json(output / "workspace-manifest.json", fingerprint(workspace))
    evidence = {
        "schema_version": 1,
        "scope": SCOPE,
        "workspace": "workspace",
        "workspace_manifest_sha256": file_sha256(output / "workspace-manifest.json"),
        "settings": settings,
        "source": state,
        **result,
        "deployed": False,
        "dvc_executed": False,
        "dvc_lock_role": "source_project_fingerprint_only_not_synthetic_data_lineage",
        "security_accepted": False,
    }
    path = output / "evidence.json"
    write_json(path, evidence)
    anchor = file_sha256(path)
    report = verify(path, anchor)
    write_json(output / "verification.json", report)
    return {**report, "evidence": path.relative_to(ROOT).as_posix(), "evidence_sha256": anchor}


def verify(evidence_path: Path, expected_sha256: str) -> dict:
    """Check all workspace bytes before loading models, then reproduce validation metrics."""
    import numpy as np
    import pandas as pd
    import yaml
    from threadpoolctl import threadpool_limits

    from src.data.download import verify_manifest
    from src.data.validation import validate_dataframe
    from src.pipeline import chronological_split, classification_metrics, config_hash
    from src.registry import LocalRegistry
    from src.serving_bundle import load_bundle

    evidence_path = evidence_path.resolve()
    base = artifact_base()
    if not evidence_path.is_relative_to(base) or file_sha256(evidence_path) != expected_sha256:
        raise ValueError("Stage-1 evidence integrity failure")
    evidence = read_json(evidence_path)
    if (
        evidence.get("schema_version") != 1
        or evidence.get("scope") != SCOPE
        or evidence.get("workspace") != "workspace"
        or evidence.get("deployed") is not False
        or evidence.get("security_accepted") is not False
        or set(evidence.get("models", {})) != set(SLOTS)
    ):
        raise ValueError("Invalid stage-1 evidence scope or models")
    workspace = contained(evidence_path.parent, evidence["workspace"])
    manifest_path = contained(evidence_path.parent, "workspace-manifest.json")
    if file_sha256(manifest_path) != evidence["workspace_manifest_sha256"]:
        raise ValueError("Workspace manifest integrity failure")
    if fingerprint(workspace) != read_json(manifest_path):
        raise ValueError("Workspace file integrity failure")
    if load_settings(workspace / "configs/lesson10.yaml") != evidence["settings"]:
        raise ValueError("Stage-1 configuration mismatch")
    raw = workspace / "data/synthetic.csv"
    dataset = read_json(workspace / "metadata/synthetic_manifest.json")
    verify_manifest(raw, dataset)
    if dataset != evidence["dataset"] or raw.read_bytes() != synthetic_csv():
        raise ValueError("Dataset is not the recorded deterministic synthetic fixture")
    config = yaml.safe_load((workspace / "configs/config.yaml").read_text(encoding="utf-8"))
    protocol = yaml.safe_load((workspace / "configs/experiments.yaml").read_text(encoding="utf-8"))
    frame = pd.read_csv(raw, sep=";")
    validate_dataframe(frame, expected_rows=320)
    parts = chronological_split(frame, config["split"])
    validation = parts["validation"]
    models = {}
    for slot, candidate in SLOTS.items():
        item = evidence["models"][slot]
        version_evidence = contained(workspace, item["evidence"])
        handoff = read_json(version_evidence)
        if (
            handoff["registry_directory"] != "registry"
            or handoff["model_name"] != MODEL_NAME
            or handoff["model_version"] != item["version"]
            or handoff["manifest_sha256"] != item["package_manifest_sha256"]
            or handoff["packaging_run_id"] != item["packaging_run_id"]
        ):
            raise ValueError("Registry version identity mismatch")
        store = LocalRegistry.from_evidence(version_evidence)
        if store.aliases():
            raise ValueError("Stage 1 cannot promote model aliases")
        gate = store.check(item["version"])
        model, metadata, receipt = load_bundle(
            contained(workspace, item["bundle"]), item["receipt_sha256"]
        )
        if (
            receipt["model_version"] != item["version"]
            or receipt["model_name"] != MODEL_NAME
            or receipt["package_manifest_sha256"] != item["package_manifest_sha256"]
            or metadata["data_manifest"] != dataset
            or metadata["git_sha"] != evidence["source"]["git_sha"]
            or metadata["data_config_sha256"] != config_hash(config)
            or metadata["protocol_sha256"] != config_hash(protocol)
            or metadata["uv_lock_sha256"] != file_sha256(workspace / "uv.lock")
            or metadata["dvc_lock_sha256"] != file_sha256(workspace / "dvc.lock")
            or metadata["source_model_sha256"] != item["source_model_sha256"]
            or metadata["source_run_id"] != item["source_run_id"]
            or metadata["parameters"] != item["parameters"]
            or metadata["metrics"] != item["metrics"]
            or gate != item["quality_gate"]
            or item["candidate"] != candidate
            or model.named_steps["model"].C != evidence["settings"][f"{slot}_c"]
        ):
            raise ValueError("Bundle/registry model metadata mismatch")
        with threadpool_limits(limits=1):
            probabilities = model.predict_proba(validation[config["data"]["features"]])
        if (
            probabilities.shape != (len(validation), 2)
            or not np.isfinite(probabilities).all()
            or (probabilities < 0).any()
            or (probabilities > 1).any()
            or not np.allclose(probabilities.sum(axis=1), 1)
            or list(model.classes_) != [0, 1]
        ):
            raise ValueError("Invalid binary model output")
        scores = probabilities[:, 1]
        metrics = classification_metrics((validation.y == "yes").astype(int), scores >= 0.5, scores)
        for key, value in metrics.items():
            if value is not None and not math.isclose(value, item["metrics"][key], abs_tol=1e-12):
                raise ValueError("Validation metrics do not reproduce")
        models[slot] = {
            "version": item["version"],
            "source_model_sha256": item["source_model_sha256"],
            "average_precision": metrics["average_precision"],
            "recall_yes": metrics["recall_yes"],
            "prediction_sha256": hashlib.sha256(scores.astype("<f8").tobytes()).hexdigest(),
            "eligible": gate["eligible"],
        }
    if (
        models["blue"]["version"] == models["green"]["version"]
        or models["blue"]["source_model_sha256"] == models["green"]["source_model_sha256"]
        or any(evidence["blocked_attempts"].values())
    ):
        raise ValueError("Models must be distinct and preparation must remain offline/isolated")
    return {
        "status": "PASS",
        "scope": SCOPE,
        "dataset_sha256": dataset["sha256"],
        "partition_rows": {name: len(part) for name, part in parts.items()},
        "models": models,
        "aliases": {},
        "deployed": False,
        "final_test_evaluated": False,
        "replay_evaluated": False,
        "network_attempts": 0,
        "historical_access_attempts": 0,
    }


def main() -> None:
    """Prepare a new synthetic run, or verify it against an independently retained hash."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--verify", type=Path)
    parser.add_argument("--expected-sha256")
    parser.add_argument("--worker-source-root", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker_source_root:
        worker(args.worker_source_root)
    elif args.verify:
        if not args.expected_sha256 or args.output or args.config:
            parser.error("Verification requires --expected-sha256 and no preparation arguments")
        print(json.dumps(verify(args.verify, args.expected_sha256), indent=2))
    else:
        if args.expected_sha256:
            parser.error("--expected-sha256 requires --verify")
        print(json.dumps(prepare(args.output, settings_path=args.config), indent=2))


if __name__ == "__main__":
    main()
