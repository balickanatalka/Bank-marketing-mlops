"""Integrity-checked skops bundles for new CT cycles; legacy packages remain unchanged."""

import hashlib
import json
from importlib.metadata import version
from pathlib import Path

import skops.io as sio
from sklearn.pipeline import Pipeline

from src.config import ROOT
from src.serving_contract import API_TO_MODEL

MODEL_NAME = "bank-marketing-ct-demo"
TRUSTED_TYPES = {"src.features.build.history_features"}


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def write_new(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False, indent=2)
        stream.write("\n")


def export_model(model, directory, *, model_version, run_id, lineage):
    """Export only a fitted binary pipeline, its lineage and approved preprocessing code."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    if not isinstance(model, Pipeline) or list(model.classes_) != [0, 1]:
        raise ValueError("A fitted binary pipeline is required")
    sio.dump(model, directory / "model.skops")
    (directory / "preprocessing.py").write_bytes((ROOT / "src/features/build.py").read_bytes())
    metadata = {
        **lineage,
        "features": list(API_TO_MODEL.values()),
        "decision_threshold": 0.5,
        "dependencies": {
            name: version(name) for name in ("scikit-learn", "numpy", "pandas", "skops")
        },
    }
    write_new(directory / "lineage.json", metadata)
    write_new(
        directory / "manifest.json",
        {
            name: sha256(directory / name)
            for name in ("model.skops", "preprocessing.py", "lineage.json")
        },
    )
    write_new(
        directory / "receipt.json",
        {
            "schema_version": 1,
            "kind": "ct_synthetic_model",
            "model_name": MODEL_NAME,
            "model_version": str(model_version),
            "run_id": run_id,
            "manifest_sha256": sha256(directory / "manifest.json"),
        },
    )
    return sha256(directory / "receipt.json")


def load_model(directory, expected_sha256):
    """Require an independent receipt anchor and exact file set before loading trusted types."""
    directory = Path(directory).resolve()
    if not expected_sha256 or sha256(directory / "receipt.json") != expected_sha256:
        raise ValueError("CT receipt anchor mismatch")
    receipt = json.loads((directory / "receipt.json").read_text(encoding="utf-8"))
    if (
        receipt["schema_version"] != 1
        or receipt["kind"] != "ct_synthetic_model"
        or receipt["model_name"] != MODEL_NAME
        or not receipt["model_version"].isdecimal()
        or int(receipt["model_version"]) < 1
        or sha256(directory / "manifest.json") != receipt["manifest_sha256"]
    ):
        raise ValueError("CT receipt/manifest mismatch")
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    required = {"model.skops", "lineage.json", "preprocessing.py"}
    if set(manifest) != required or {p.name for p in directory.iterdir()} != required | {
        "manifest.json",
        "receipt.json",
    }:
        raise ValueError("Unexpected CT bundle files")
    for name in required:
        target = directory / name
        if (
            target.is_symlink()
            or target.resolve().parent != directory
            or sha256(target) != manifest[name]
        ):
            raise ValueError("CT artifact integrity mismatch")
    metadata = json.loads((directory / "lineage.json").read_text(encoding="utf-8"))
    if metadata["features"] != list(API_TO_MODEL.values()) or metadata["decision_threshold"] != 0.5:
        raise ValueError("CT feature/threshold contract mismatch")
    if sha256(ROOT / "src/features/build.py") != manifest["preprocessing.py"]:
        raise ValueError("CT preprocessing differs from the reviewed runtime")
    if any(version(name) != pinned for name, pinned in metadata["dependencies"].items()):
        raise ValueError("CT runtime dependencies differ")
    unknown = set(sio.get_untrusted_types(file=directory / "model.skops"))
    if not unknown <= TRUSTED_TYPES:
        raise ValueError("Unapproved CT serialization types")
    model = sio.load(directory / "model.skops", trusted=list(TRUSTED_TYPES))
    if not isinstance(model, Pipeline) or list(model.classes_) != [0, 1]:
        raise ValueError("Invalid CT model type")
    return model, metadata, receipt
