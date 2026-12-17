"""One frozen synthetic holdout cannot become a repeated model-selection loop."""

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from scripts import final_evaluation as final
from scripts.ci_smoke import synthetic_fixture
from src.config import load_config


@pytest.fixture
def release(tmp_path, monkeypatch):
    monkeypatch.setattr(final, "ROOT", tmp_path)
    csv = tmp_path / "final_test.csv"
    synthetic_fixture().iloc[:40].to_csv(csv, index=False)
    prepared = {
        "raw_sha256": "a" * 64,
        "config_sha256": "b" * 64,
        "splits": {
            "train": {"start_inclusive": 0, "end_exclusive": 240, "rows": 240},
            "validation": {"start_inclusive": 240, "end_exclusive": 300, "rows": 60},
            "final_test": {
                "start_inclusive": 300,
                "end_exclusive": 340,
                "rows": 40,
                "sha256": final.sha256(csv),
            },
            "replay": {"start_inclusive": 340, "end_exclusive": 400, "rows": 60},
        },
    }
    partitions = tmp_path / "metadata.json"
    partitions.write_text(json.dumps(prepared))
    metadata = {
        "raw_sha256": "a" * 64,
        "data_config_sha256": "b" * 64,
        "data_manifest": {"rows": 400},
        "split": load_config()["split"],
        "evaluation_split": "validation",
        "final_test_evaluated": False,
        "replay_evaluated": False,
        "source_run_id": "c" * 32,
        "git_sha": "d" * 40,
        "schema": dict.fromkeys(load_config()["data"]["features"]),
        "parameters": {"decision_threshold": 0.5},
    }

    class FrozenModel:
        calls = 0
        fail = False

        def fit(self, *args):
            pytest.fail("Final evaluation must never fit a model")

        def predict_proba(self, frame):
            self.calls += 1
            if self.fail:
                raise RuntimeError("synthetic inference fault")
            scores = np.where(frame.age > 50, 0.9, 0.1)
            return np.column_stack((1 - scores, scores))

    model = FrozenModel()
    monkeypatch.setattr(
        final,
        "load_bundle",
        lambda *a: (
            model,
            metadata,
            {
                "model_version": "2",
                "model_name": "synthetic-final-test-model",
            },
        ),
    )
    frozen = final.freeze(tmp_path / "bundle", "e" * 64, partitions, final.sha256(partitions))
    assert model.calls == 0
    return SimpleNamespace(
        csv=csv,
        partitions=partitions,
        metadata=metadata,
        model=model,
        frozen=Path(frozen["freeze"]),
        anchor=frozen["freeze_sha256"],
    )


def test_frozen_holdout_is_reported_once_and_never_used_for_promotion(release):
    before = final.sha256(release.csv)
    result = final.evaluate(release.frozen, release.anchor, release.csv)
    assert result["status"] == "REPORT_ONLY" and result["metrics"]["average_precision"] == 1
    assert result["selection_permitted"] is False and result["promotion_permitted"] is False
    assert (
        final.evaluate(release.frozen, release.anchor, release.csv)["status"] == "ALREADY_REPORTED"
    )
    assert release.model.calls == 1 and final.sha256(release.csv) == before


def test_another_model_cannot_reserve_the_same_holdout(release):
    with pytest.raises(FileExistsError):
        final.freeze(
            release.csv.parent / "different-model",
            "f" * 64,
            release.partitions,
            final.sha256(release.partitions),
        )


def test_newline_conversion_cannot_create_another_final_test(release):
    prepared = json.loads(release.partitions.read_text())
    different_bytes = release.csv.read_bytes().replace(b"\r\n", b"\n") + b"\n"
    release.csv.write_bytes(different_bytes)
    prepared["splits"]["final_test"]["sha256"] = final.sha256(release.csv)
    release.partitions.write_text(json.dumps(prepared))
    with pytest.raises(FileExistsError):
        final.freeze(
            release.csv.parent / "bundle",
            "e" * 64,
            release.partitions,
            final.sha256(release.partitions),
        )


def test_exported_seal_prevents_reuse_in_a_fresh_checkout(release, monkeypatch):
    import shutil

    final.evaluate(release.frozen, release.anchor, release.csv)
    fresh = release.csv.parent / "fresh-checkout"
    fresh.mkdir()
    shutil.copytree(release.csv.parent / "metadata", fresh / "metadata")
    monkeypatch.setattr(final, "ROOT", fresh)
    with pytest.raises(ValueError, match="already consumed"):
        final.freeze(
            release.csv.parent / "bundle",
            "e" * 64,
            release.partitions,
            final.sha256(release.partitions),
        )
    assert release.model.calls == 1


def test_bad_partition_and_bad_freeze_anchor_block_before_scoring(release):
    with pytest.raises(ValueError, match="anchor"):
        final.evaluate(release.frozen, "0" * 64, release.csv)
    release.csv.write_text("wrong data")
    with pytest.raises(ValueError, match="differs"):
        final.evaluate(release.frozen, release.anchor, release.csv)
    assert release.model.calls == 0


def test_interrupted_scoring_remains_consumed_without_silent_retry(release):
    release.model.fail = True
    with pytest.raises(RuntimeError, match="inference fault"):
        final.evaluate(release.frozen, release.anchor, release.csv)
    with pytest.raises(ValueError, match="consumed"):
        final.evaluate(release.frozen, release.anchor, release.csv)
    assert release.model.calls == 1


def test_prior_holdout_use_blocks_freezing(release):
    release.metadata["final_test_evaluated"] = True
    with pytest.raises(ValueError, match="untouched"):
        final.freeze(
            release.csv.parent / "bundle",
            "e" * 64,
            release.partitions,
            final.sha256(release.partitions),
        )


@pytest.mark.parametrize("invalid", [0, -1, True, 1])
def test_invalid_or_wrong_sized_split_cannot_be_frozen(release, invalid):
    prepared = json.loads(release.partitions.read_text())
    prepared["splits"]["final_test"]["rows"] = invalid
    release.partitions.write_text(json.dumps(prepared))
    with pytest.raises(ValueError, match="chronology"):
        final.freeze(
            release.csv.parent / "bundle",
            "e" * 64,
            release.partitions,
            final.sha256(release.partitions),
        )
