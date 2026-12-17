"""Exercise the published image digest in an ephemeral demo with a fresh synthetic model."""

import argparse
import json
import re
import subprocess
from pathlib import Path

import yaml

from scripts.container_smoke import check_image
from scripts.prepare_lesson10 import ROOT, contained, file_sha256, prepare, read_json, write_json

DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
REFERENCE = re.compile(r"ghcr\.io/[a-z0-9_.-]+/[a-z0-9_.-]+@sha256:[0-9a-f]{64}")


def retained_lineage(evidence: Path, expected_sha256: str) -> dict:
    """Keep retrievable code/config/data/run identities after the ephemeral runner expires."""
    if file_sha256(evidence) != expected_sha256:
        raise ValueError("Preparation evidence integrity mismatch")
    source = read_json(evidence)
    if source["source"]["working_tree_dirty"] is not False:
        raise ValueError("Published staging requires retrievable committed source")
    revision = source["source"]["git_sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Missing committed code identity")
    workspace = contained(evidence.parent, source["workspace"])
    manifest_path = evidence.parent / "workspace-manifest.json"
    if file_sha256(manifest_path) != source["workspace_manifest_sha256"]:
        raise ValueError("Preparation manifest integrity mismatch")
    manifest = read_json(manifest_path)
    names = [
        name
        for name in manifest
        if name.startswith(("src/", "scripts/", "configs/"))
        or name in {"uv.lock", "pyproject.toml", ".python-version"}
    ]
    required = {"uv.lock", ".python-version", "configs/config.yaml", "configs/experiments.yaml"}
    if not required <= set(names):
        raise ValueError("Incomplete staging configuration lineage")
    for name in names:
        if file_sha256(contained(workspace, name)) != manifest[name]:
            raise ValueError("Staging source/configuration integrity mismatch")
    blue = source["models"]["blue"]
    for name in ("source_run_id", "packaging_run_id"):
        if not re.fullmatch(r"[0-9a-f]{32}", blue[name]):
            raise ValueError("Missing experiment lineage")
    dataset = source["dataset"]
    if (
        dataset["scope"] != "lesson10_stage1_synthetic_only"
        or file_sha256(contained(workspace, "data/synthetic.csv")) != dataset["sha256"]
    ):
        raise ValueError("Synthetic data lineage mismatch")
    return {
        "code_git_sha": revision,
        "working_tree_dirty": False,
        "source_sha256": {name: manifest[name] for name in names},
        "configurations": {
            name: yaml.safe_load(contained(workspace, name).read_text(encoding="utf-8"))
            for name in names
            if name.startswith("configs/") and name.endswith(".yaml")
        },
        "dataset": dataset,
        "model": {
            name: blue[name]
            for name in (
                "version",
                "candidate",
                "source_run_id",
                "packaging_run_id",
                "parameters",
                "metrics",
                "package_manifest_sha256",
                "source_model_sha256",
                "receipt_sha256",
            )
        },
    }


def validate_reference(image: str, expected_digest: str, published: list) -> None:
    """Require an immutable GHCR reference recorded by the successful publication step."""
    if (
        not DIGEST.fullmatch(expected_digest)
        or not REFERENCE.fullmatch(image)
        or image.rsplit("@", 1)[-1] != expected_digest
        or not isinstance(published, list)
        or image not in published
    ):
        raise ValueError("Staging requires the exact published image digest")


def run(image: str, expected_digest: str, registry_digests: Path, output: Path) -> dict:
    """Pull and probe one published candidate; retain failures and never build or promote.

    The existing smoke runner owns a unique container and removes it in its finally
    block. Models and training evidence stay in the ignored lesson-10 directory;
    only the small staging report is intended for CI artifact upload.
    """
    validate_reference(image, expected_digest, read_json(registry_digests))
    output = output.resolve()
    base = (ROOT / "artifacts/ci").resolve()
    if output == base or not output.is_relative_to(base):
        raise ValueError("Use a new isolated artifacts/ci staging directory")
    output.mkdir(parents=True, exist_ok=False)
    try:
        subprocess.run(["docker", "pull", image], check=True, capture_output=True, timeout=180)
        inspected = json.loads(
            subprocess.check_output(["docker", "image", "inspect", image], text=True, timeout=30)
        )
        if (
            len(inspected) != 1
            or inspected[0].get("Descriptor", {}).get("digest") != expected_digest
            or image not in inspected[0].get("RepoDigests", [])
        ):
            raise ValueError("Pulled image identity differs from the verified published candidate")
        prepared = prepare()
        evidence = contained(ROOT, prepared["evidence"])
        lineage = retained_lineage(evidence, prepared["evidence_sha256"])
        source = read_json(evidence)
        blue = source["models"]["blue"]
        bundle = contained(evidence.parent / source["workspace"], blue["bundle"])
        smoke = check_image(image, bundle, blue["receipt_sha256"])
        if smoke.get("status") != "PASS" or smoke.get("with_model") is not True:
            raise ValueError("Staging requires successful HTTP prediction with the synthetic model")
        report = {
            "status": "PASS",
            "scope": "ephemeral_published_image_demo_synthetic_model",
            "image": image,
            "verified_image_digest": expected_digest,
            "runtime_image_id": inspected[0]["Id"],
            "model_receipt_sha256": blue["receipt_sha256"],
            "preparation_evidence_sha256": prepared["evidence_sha256"],
            "lineage": lineage,
            "http": smoke,
            "production_deployed": False,
            "slo_measured": False,
        }
        write_json(output / "report.json", report)
        return report
    except Exception as error:
        write_json(
            output / "failure.json",
            {"status": "FAIL", "image": image, "error_type": type(error).__name__},
        )
        raise


def main() -> None:
    """Require explicit execution before pulling an image or starting the demo container."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--expected-digest", required=True)
    parser.add_argument("--registry-digests", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        parser.error("Explicit --execute required")
    print(json.dumps(run(args.image, args.expected_digest, args.registry_digests, args.output)))


if __name__ == "__main__":
    main()
