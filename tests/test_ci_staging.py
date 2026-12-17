"""Check immutable deployment identity and failure propagation without a Docker daemon."""

import json
import subprocess
from types import SimpleNamespace

import pytest

from scripts import ci_staging

DIGEST = "sha256:" + "a" * 64
IMAGE = "ghcr.io/student/bank-marketing@" + DIGEST


@pytest.mark.parametrize(
    "image,digest,published",
    [
        ("ghcr.io/student/bank-marketing:latest", DIGEST, [IMAGE]),
        (IMAGE, "sha256:" + "b" * 64, [IMAGE]),
        (IMAGE, DIGEST, []),
        (IMAGE, DIGEST, {"image": IMAGE}),
        (IMAGE, DIGEST, ["ghcr.io/another/project@" + DIGEST]),
        ("ghcr.io/student/bank-marketing@sha256:abc", "sha256:abc", [IMAGE]),
    ],
)
def test_unpublished_or_mutable_image_is_rejected(image, digest, published):
    with pytest.raises(ValueError, match="exact published"):
        ci_staging.validate_reference(image, digest, published)


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.setattr(ci_staging, "ROOT", tmp_path)
    published = tmp_path / "registry-digest.json"
    published.write_text(json.dumps([IMAGE]))
    source = tmp_path / "artifacts/lesson10/source"
    bundle = source / "workspace/bundles/blue"
    bundle.mkdir(parents=True)
    workspace = source / "workspace"
    for name in (
        "uv.lock",
        ".python-version",
        "pyproject.toml",
        "src/features/build.py",
        "src/serving.py",
        "configs/config.yaml",
        "configs/experiments.yaml",
        "data/synthetic.csv",
    ):
        target = workspace / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("synthetic fixture\n")
    manifest = {
        path.relative_to(workspace).as_posix(): ci_staging.file_sha256(path)
        for path in workspace.rglob("*")
        if path.is_file()
    }
    manifest_path = source / "workspace-manifest.json"
    manifest_path.write_text(json.dumps(manifest))
    evidence = source / "evidence.json"
    evidence.write_text(
        json.dumps(
            {
                "workspace": "workspace",
                "source": {"git_sha": "d" * 40, "working_tree_dirty": False},
                "workspace_manifest_sha256": ci_staging.file_sha256(manifest_path),
                "dataset": {
                    "scope": "lesson10_stage1_synthetic_only",
                    "sha256": manifest["data/synthetic.csv"],
                },
                "models": {
                    "blue": {
                        "bundle": "bundles/blue",
                        "receipt_sha256": "b" * 64,
                        "version": "1",
                        "candidate": "logistic",
                        "source_run_id": "e" * 32,
                        "packaging_run_id": "f" * 32,
                        "parameters": {"seed": 42},
                        "metrics": {},
                        "package_manifest_sha256": "a" * 64,
                        "source_model_sha256": "b" * 64,
                    }
                },
            }
        )
    )
    commands = []

    def docker(command, **kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=0)

    def inspect(command, **kwargs):
        commands.append(command)
        return json.dumps(
            [{"Descriptor": {"digest": DIGEST}, "RepoDigests": [IMAGE], "Id": "sha256:runtime"}]
        )

    monkeypatch.setattr(ci_staging.subprocess, "run", docker)
    monkeypatch.setattr(ci_staging.subprocess, "check_output", inspect)
    monkeypatch.setattr(
        ci_staging,
        "prepare",
        lambda: {
            "evidence": evidence.relative_to(tmp_path).as_posix(),
            "evidence_sha256": ci_staging.file_sha256(evidence),
        },
    )
    calls = []

    def smoke(image, model, receipt):
        calls.append((image, model, receipt))
        return {"status": "PASS", "with_model": True}

    monkeypatch.setattr(ci_staging, "check_image", smoke)
    return SimpleNamespace(
        published=published,
        output=tmp_path / "artifacts/ci/staging",
        bundle=bundle,
        commands=commands,
        calls=calls,
        evidence=evidence,
    )


def test_demo_probes_published_digest_with_model_and_exports_only_report(demo):
    result = ci_staging.run(IMAGE, DIGEST, demo.published, demo.output)
    assert result["status"] == "PASS" and result["image"] == IMAGE
    assert result["production_deployed"] is False and result["slo_measured"] is False
    assert result["lineage"]["model"]["source_run_id"] == "e" * 32
    assert "configs/config.yaml" in result["lineage"]["configurations"]
    assert demo.calls == [(IMAGE, demo.bundle, "b" * 64)]
    assert demo.commands == [["docker", "pull", IMAGE], ["docker", "image", "inspect", IMAGE]]
    assert {p.name for p in demo.output.iterdir()} == {"report.json"}


def test_failed_pull_preserves_failure_without_starting_demo(demo, monkeypatch):
    def failed(command, **kwargs):
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(ci_staging.subprocess, "run", failed)
    with pytest.raises(subprocess.CalledProcessError):
        ci_staging.run(IMAGE, DIGEST, demo.published, demo.output)
    assert not demo.calls
    assert json.loads((demo.output / "failure.json").read_text())["status"] == "FAIL"
    assert not (demo.output / "report.json").exists()


@pytest.mark.parametrize("damage", ["digest", "repository", "multiple_images"])
def test_wrong_pulled_identity_blocks_model_loading(demo, monkeypatch, damage):
    inspected = {"Descriptor": {"digest": DIGEST}, "RepoDigests": [IMAGE]}
    if damage == "digest":
        inspected["Descriptor"]["digest"] = "sha256:" + "d" * 64
    elif damage == "repository":
        inspected["RepoDigests"] = []
    payload = [inspected, inspected] if damage == "multiple_images" else [inspected]
    monkeypatch.setattr(ci_staging.subprocess, "check_output", lambda *a, **k: json.dumps(payload))
    monkeypatch.setattr(ci_staging, "prepare", lambda: pytest.fail("Training must remain blocked"))
    with pytest.raises(ValueError, match="identity"):
        ci_staging.run(IMAGE, DIGEST, demo.published, demo.output)
    assert not demo.calls and not (demo.output / "report.json").exists()


@pytest.mark.parametrize("result", [{"status": "FAIL", "with_model": True}, {"status": "PASS"}])
def test_missing_prediction_evidence_cannot_pass(demo, monkeypatch, result):
    monkeypatch.setattr(ci_staging, "check_image", lambda *args: result)
    with pytest.raises(ValueError, match="HTTP prediction"):
        ci_staging.run(IMAGE, DIGEST, demo.published, demo.output)
    assert (demo.output / "failure.json").exists() and not (demo.output / "report.json").exists()


def test_http_exception_is_a_failed_delivery(demo, monkeypatch):
    def unavailable(*args):
        raise RuntimeError("readiness failed")

    monkeypatch.setattr(ci_staging, "check_image", unavailable)
    with pytest.raises(RuntimeError, match="readiness"):
        ci_staging.run(IMAGE, DIGEST, demo.published, demo.output)
    assert json.loads((demo.output / "failure.json").read_text())["status"] == "FAIL"


def test_existing_evidence_is_never_overwritten(demo):
    demo.output.mkdir(parents=True)
    sentinel = demo.output / "report.json"
    sentinel.write_text("previous evidence")
    with pytest.raises(FileExistsError):
        ci_staging.run(IMAGE, DIGEST, demo.published, demo.output)
    assert sentinel.read_text() == "previous evidence" and not demo.commands


def test_output_outside_ci_is_rejected_before_docker(demo):
    with pytest.raises(ValueError, match="isolated"):
        ci_staging.run(IMAGE, DIGEST, demo.published, demo.output.parents[2] / "models")
    assert not demo.commands


def test_cli_without_execute_cannot_pull_or_start_demo(demo, monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        [
            "ci_staging",
            "--image",
            IMAGE,
            "--expected-digest",
            DIGEST,
            "--registry-digests",
            str(demo.published),
            "--output",
            str(demo.output),
        ],
    )
    with pytest.raises(SystemExit) as result:
        ci_staging.main()
    assert result.value.code == 2 and not demo.commands


@pytest.mark.parametrize("damage", ["dirty", "missing_run", "tampered_config", "wrong_anchor"])
def test_staging_requires_retained_retrievable_lineage(demo, damage):
    evidence = json.loads(demo.evidence.read_text())
    if damage == "dirty":
        evidence["source"]["working_tree_dirty"] = True
    elif damage == "missing_run":
        evidence["models"]["blue"]["source_run_id"] = ""
    elif damage == "tampered_config":
        (demo.evidence.parent / "workspace/configs/config.yaml").write_text("changed")
    demo.evidence.write_text(json.dumps(evidence))
    expected = "0" * 64 if damage == "wrong_anchor" else ci_staging.file_sha256(demo.evidence)
    with pytest.raises(ValueError):
        ci_staging.retained_lineage(demo.evidence, expected)
