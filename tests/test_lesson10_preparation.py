"""Stage-1 preparation uses fresh synthetic workspaces, never workstation models."""

import io
import shutil
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pandas as pd
import pytest
import yaml

from scripts import prepare_lesson10 as preparation


@pytest.fixture(scope="module")
def prepared():
    parent = preparation.ROOT / "artifacts/lesson10" / ("test-" + uuid4().hex)
    first = preparation.prepare(parent / "first")
    second = preparation.prepare(parent / "second")
    return parent, first, second


def evidence_path(report):
    return preparation.ROOT / report["evidence"]


def test_two_real_versions_are_eligible_and_not_promoted(prepared):
    _, first, _ = prepared
    assert first["status"] == "PASS"
    assert first["models"]["blue"]["version"] == "1"
    assert first["models"]["green"]["version"] == "2"
    assert (
        first["models"]["blue"]["source_model_sha256"]
        != first["models"]["green"]["source_model_sha256"]
    )
    assert first["aliases"] == {}
    assert first["deployed"] is False
    assert first["partition_rows"] == {
        "train": 192,
        "validation": 48,
        "final_test": 32,
        "replay": 48,
    }
    assert first["final_test_evaluated"] is False
    assert first["replay_evaluated"] is False
    for slot in ("blue", "green"):
        assert first["models"][slot]["eligible"] is True
        assert first["models"][slot]["average_precision"] == 1
        assert first["models"][slot]["recall_yes"] == 1


def test_independent_runs_reproduce_data_models_and_predictions(prepared):
    parent, first, second = prepared
    assert first["dataset_sha256"] == second["dataset_sha256"]
    for slot in ("blue", "green"):
        assert first["models"][slot] == second["models"][slot]
    one = preparation.read_json(evidence_path(first))
    two = preparation.read_json(evidence_path(second))
    assert one["models"]["blue"]["source_run_id"] != two["models"]["blue"]["source_run_id"]
    assert (parent / "first/workspace/registry/registry.db").is_file()
    assert (parent / "second/workspace/registry/registry.db").is_file()
    assert first["network_attempts"] == first["historical_access_attempts"] == 0


def test_verification_does_not_change_workspace_or_registry(prepared):
    _, first, _ = prepared
    path = evidence_path(first)
    before = preparation.fingerprint(path.parent / "workspace")
    report = preparation.verify(path, first["evidence_sha256"])
    assert report["models"] == first["models"]
    assert preparation.fingerprint(path.parent / "workspace") == before


def test_existing_output_is_never_overwritten(prepared):
    _, first, _ = prepared
    path = evidence_path(first)
    before = preparation.file_sha256(path)
    with pytest.raises(FileExistsError):
        preparation.prepare(path.parent)
    assert preparation.file_sha256(path) == before


def test_preparation_cannot_add_files_inside_an_existing_run(prepared):
    _, first, _ = prepared
    parent = evidence_path(first).parent
    before = preparation.fingerprint(parent)
    with pytest.raises(ValueError, match="inside an existing prepared run"):
        preparation.prepare(parent / "workspace/new-run")
    assert preparation.fingerprint(parent) == before


def test_wrong_external_anchor_is_rejected_before_model_loading(prepared, monkeypatch):
    import src.serving_bundle

    _, first, _ = prepared
    monkeypatch.setattr(
        src.serving_bundle, "load_bundle", lambda *args: pytest.fail("Loaded model")
    )
    with pytest.raises(ValueError, match="evidence integrity"):
        preparation.verify(evidence_path(first), "0" * 64)


@pytest.mark.parametrize(
    "relative",
    [
        "data/synthetic.csv",
        "bundles/blue/package/model/MLmodel",
        "bundles/blue/package/model/model.skops",
        "bundles/green/receipt.json",
        "registry/registry.db",
        "configs/experiments.yaml",
        "result.json",
    ],
)
def test_corrupt_data_models_metadata_or_database_are_rejected(prepared, relative, monkeypatch):
    import src.serving_bundle

    parent, first, _ = prepared
    original = evidence_path(first)
    quarantine = parent / ("tamper-" + uuid4().hex)
    shutil.copytree(original.parent, quarantine)
    target = quarantine / "workspace" / relative
    target.write_bytes(target.read_bytes() + b"\nCORRUPTED")
    monkeypatch.setattr(
        src.serving_bundle, "load_bundle", lambda *args: pytest.fail("Loaded model")
    )
    with pytest.raises(ValueError, match="Workspace file integrity"):
        preparation.verify(quarantine / "evidence.json", first["evidence_sha256"])


def test_tampered_handoff_is_rejected(prepared):
    parent, first, _ = prepared
    original = evidence_path(first)
    quarantine = parent / ("handoff-" + uuid4().hex)
    quarantine.mkdir()
    data = preparation.read_json(original)
    data["models"]["green"]["version"] = "1"
    preparation.write_json(quarantine / "evidence.json", data)
    with pytest.raises(ValueError, match="evidence integrity"):
        preparation.verify(quarantine / "evidence.json", first["evidence_sha256"])


def test_dummy_is_still_blocked_by_existing_registry_gate(prepared, tmp_path, monkeypatch):
    from src import registry
    from src.pipeline import chronological_split

    _, first, _ = prepared
    workspace = evidence_path(first).parent / "workspace"
    monkeypatch.setattr(registry, "ROOT", workspace)
    batch = workspace / "artifacts/lesson5/synthetic"
    package = tmp_path / "dummy-package"
    config = yaml.safe_load((workspace / "configs/config.yaml").read_text(encoding="utf-8"))
    frame = pd.read_csv(workspace / "data/synthetic.csv", sep=";")
    validation = chronological_split(frame, config["split"])["validation"]
    digest = registry.package_existing(batch, "dummy", package, validation)
    store = registry.LocalRegistry(tmp_path / "negative-registry", name=preparation.MODEL_NAME)
    version = store.register(package, digest)
    with pytest.raises(ValueError, match="Validation AP/recall gate failed"):
        store.check(version)
    assert store.aliases() == {}


@pytest.mark.parametrize(
    "change",
    [
        {"green_c": 1.0},
        {"green_c": 0},
        {"green_c": float("nan")},
        {"green_c": True},
        {"seed": -1},
        {"seed": True},
        {"schema_version": 2},
        {"unknown": 1},
    ],
)
def test_invalid_configuration_fails_before_training(tmp_path, change):
    settings = {"schema_version": 1, "seed": 42, "blue_c": 1.0, "green_c": 0.25, **change}
    path = tmp_path / "settings.yaml"
    path.write_text(yaml.safe_dump(settings), encoding="utf-8")
    with pytest.raises(ValueError):
        preparation.load_settings(path)


def test_output_outside_lesson10_is_rejected():
    outside = preparation.ROOT / "artifacts" / ("forbidden-lesson10-" + uuid4().hex)
    with pytest.raises(ValueError, match="Outputs must remain"):
        preparation.prepare(outside)
    assert not outside.exists()


@pytest.mark.parametrize("relative", ["../outside", "a/../../outside", str(Path.cwd().anchor)])
def test_artifact_path_cannot_escape_workspace(tmp_path, relative):
    with pytest.raises(ValueError, match="Artifact path"):
        preparation.contained(tmp_path, relative)


def test_fixture_is_deterministic_and_manifest_ready():
    from src.data.validation import validate_dataframe

    first = preparation.synthetic_csv()
    assert first == preparation.synthetic_csv()
    report = validate_dataframe(pd.read_csv(io.BytesIO(first), sep=";"), expected_rows=320)
    assert report["rows"] == 320


@pytest.mark.parametrize("manifest_rows", [320, 41188, None])
def test_training_loader_obeys_manifest_rows_and_keeps_uci_default(monkeypatch, manifest_rows):
    from scripts.ci_smoke import synthetic_fixture
    from src import experiments
    from src.config import load_config

    rows = manifest_rows or 41188
    frame = pd.concat([synthetic_fixture()] * (rows // 320 + 1), ignore_index=True).iloc[:rows]
    manifest = {"sha256": "synthetic", **({"rows": manifest_rows} if manifest_rows else {})}
    monkeypatch.setattr(experiments, "ensure_data", lambda *args: manifest)
    monkeypatch.setattr(experiments.pd, "read_csv", lambda *args, **kwargs: frame.copy())
    train, validation, actual_manifest = experiments.training_inputs(load_config())
    assert len(train) == int(rows * 0.6)
    assert len(validation) == int(rows * 0.15)
    assert actual_manifest == manifest


def test_worker_guard_rejects_network_and_historical_reads(prepared):
    _, first, _ = prepared
    workspace = evidence_path(first).parent / "workspace"
    code = (
        "from pathlib import Path; import socket; "
        "from scripts.prepare_lesson10 import install_worker_guard; "
        f"events=install_worker_guard(Path({str(preparation.ROOT)!r})); "
        "\ntry: socket.getaddrinfo('example.invalid',443)"
        "\nexcept PermissionError: pass"
        "\nelse: raise AssertionError('Network allowed')"
        f"\ntry: Path({str(preparation.ROOT / 'data/forbidden-stage1.csv')!r}).read_bytes()"
        "\nexcept PermissionError: pass"
        "\nelse: raise AssertionError('Historical access allowed')"
        "\nassert events['network'] and events['historical_access']"
    )
    result = subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=workspace,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr


def test_workspace_manifest_hash_is_checked_before_opening_models(prepared, monkeypatch):
    import src.serving_bundle

    parent, first, _ = prepared
    original = evidence_path(first)
    quarantine = parent / ("manifest-" + uuid4().hex)
    quarantine.mkdir()
    shutil.copyfile(original, quarantine / "evidence.json")
    preparation.write_json(quarantine / "workspace-manifest.json", {"../outside": "0" * 64})
    monkeypatch.setattr(
        src.serving_bundle, "load_bundle", lambda *args: pytest.fail("Loaded model")
    )
    with pytest.raises(ValueError, match="Workspace manifest integrity"):
        preparation.verify(quarantine / "evidence.json", first["evidence_sha256"])
