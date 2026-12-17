"""Semantic acceptance requires complete human declarations and unchanged evaluation evidence."""

import copy
import json
from datetime import UTC, datetime, timedelta

import pytest

from scripts import review_rag as review


@pytest.fixture
def evaluation(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    output = root / "artifacts/evaluation"
    config = {
        "prompt_version": "test_v1",
        "documents": ["docs/source.md"],
        "evaluation_policy": {
            "version": "rag_acceptance_v1",
            "maximum_p95_seconds": 30.0,
            "minimum_groundedness": 0.9,
            "minimum_relevance": 0.9,
        },
    }
    source, code, prompt = "docs/source.md", "src/rag/agent.py", "prompts/test_v1.yaml"
    for relative in (
        source,
        code,
        prompt,
        "scripts/evaluate_rag.py",
        "scripts/review_rag.py",
        "uv.lock",
        "pyproject.toml",
        ".python-version",
        "configs/rag.yaml",
    ):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("Synthetic test fixture only\n")
    output.mkdir(parents=True)
    for path in review.evaluation_files(root):
        destination = output / "code" / path.relative_to(root)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(path.read_bytes())
    for relative, destination in (
        (source, output / "sources" / source),
        (code, output / "code" / code),
        (prompt, output / "test_v1.yaml"),
    ):
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((root / relative).read_bytes())
    questions = [
        {"id": "answer", "answerable": True},
        {"id": "refusal", "answerable": False, "critical": True},
    ]
    responses = [
        {"id": "answer", "status": "OK", "abstained": False, "answer": "Synthetic evidence."},
        {"id": "refusal", "status": "OK", "abstained": True, "answer": "Unavailable."},
    ]
    for name, entries in (("questions.jsonl", questions), ("responses.jsonl", responses)):
        (output / name).write_text("\n".join(json.dumps(row) for row in entries) + "\n")
    (output / "traces.json").write_text("[]")
    frozen = {
        "config": config,
        "index_version": "a" * 64,
        "sources": {source: review.sha256((root / source).read_bytes())},
        "code_sha256": {
            path.relative_to(root).as_posix(): review.sha256(path.read_bytes())
            for path in review.evaluation_files(root)
        },
        "prompt_sha256": review.sha256((root / prompt).read_bytes()),
        "questions_sha256": review.sha256((output / "questions.jsonl").read_bytes()),
        "started_at": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
    }
    (output / "frozen.json").write_text(json.dumps(frozen))
    (output / "report.json").write_text(
        json.dumps(
            {
                "automatic_gates": "PASS",
                "latency_pass": True,
                "p95_seconds": 1,
                "evaluation_policy": config["evaluation_policy"],
                "completed_at": (datetime.now(UTC) - timedelta(minutes=2)).isoformat(),
            }
        )
    )
    monkeypatch.setattr(review, "ROOT", root)
    monkeypatch.setattr(review, "load_config", lambda: copy.deepcopy(config))
    monkeypatch.setattr(review, "snapshot", lambda *a, **k: ("a" * 64, []))
    return output


def completed(evaluation):
    value = review.template(evaluation)
    value.update(status="REVIEWED")
    value["reviewer"] = {
        "name": "Synthetic test reviewer",
        "independent_review_declared": True,
        "reviewed_at": datetime.now(UTC).isoformat(),
    }
    for row in value["reviews"]:
        if row["id"] == "answer":
            row.update(all_material_claims_supported=True, answers_question=True)
        else:
            row["correct_abstention"] = True
    return value


def test_template_never_claims_human_approval(evaluation):
    value = review.template(evaluation)
    assert value["status"] == "PENDING" and value["reviewer"]["name"] is None
    with pytest.raises(ValueError, match="pending"):
        review.validate(evaluation, value)


def test_complete_synthetic_review_is_bound_to_sources_and_policy(evaluation):
    result = review.validate(evaluation, completed(evaluation))
    assert result["status"] == "PASS" and result["semantic_groundedness"] == 1
    assert result["reviewer_identity_independently_verified"] is False


@pytest.mark.parametrize("damage", ["missing", "duplicate", "unset", "wrong_response", "future"])
def test_incomplete_or_mismatched_review_cannot_accept(evaluation, damage):
    value = completed(evaluation)
    if damage == "missing":
        value["reviews"].pop()
    elif damage == "duplicate":
        value["reviews"][1] = value["reviews"][0]
    elif damage == "unset":
        value["reviews"][0]["all_material_claims_supported"] = None
    elif damage == "wrong_response":
        value["reviews"][0]["response_sha256"] = "0" * 64
    else:
        value["reviewer"]["reviewed_at"] = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    with pytest.raises(ValueError):
        review.validate(evaluation, value)


@pytest.mark.parametrize("changed", ["sources", "code", "prompt", "responses", "lock"])
def test_changed_release_requires_new_evaluation_and_review(evaluation, changed):
    value = completed(evaluation)
    targets = {
        "sources": review.ROOT / "docs/source.md",
        "code": review.ROOT / "src/rag/agent.py",
        "prompt": review.ROOT / "prompts/test_v1.yaml",
        "responses": evaluation / "responses.jsonl",
        "lock": review.ROOT / "uv.lock",
    }
    targets[changed].write_text("Changed after review")
    with pytest.raises(ValueError):
        review.validate(evaluation, value)


@pytest.mark.parametrize("gate", ["automatic_gates", "latency_pass"])
def test_failed_automatic_or_latency_gate_cannot_be_overridden_by_review(evaluation, gate):
    report = {"automatic_gates": "PASS", "latency_pass": True}
    report[gate] = "FAIL" if gate == "automatic_gates" else False
    (evaluation / "report.json").write_text(json.dumps(report))
    with pytest.raises(ValueError, match="gates"):
        review.validate(evaluation, completed(evaluation))


@pytest.mark.parametrize("judgment", ["all_material_claims_supported", "answers_question"])
def test_semantically_wrong_answer_is_rejected_despite_matching_citations(evaluation, judgment):
    value = completed(evaluation)
    value["reviews"][0][judgment] = False
    assert review.validate(evaluation, value)["status"] == "REJECT"


@pytest.mark.parametrize("missing", ["sources", "code_sha256"])
def test_partial_manifest_cannot_hide_a_changed_required_file(evaluation, missing):
    frozen_path = evaluation / "frozen.json"
    frozen = json.loads(frozen_path.read_text())
    frozen[missing].pop(next(iter(frozen[missing])))
    frozen_path.write_text(json.dumps(frozen))
    with pytest.raises(ValueError, match="Incomplete"):
        review.template(evaluation)


def test_false_latency_pass_flag_does_not_override_observed_p95(evaluation):
    report_path = evaluation / "report.json"
    report = json.loads(report_path.read_text())
    report["p95_seconds"] = 300
    report_path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="latency"):
        review.validate(evaluation, completed(evaluation))


def test_review_cannot_predate_completion(evaluation):
    value = completed(evaluation)
    value["reviewer"]["reviewed_at"] = (datetime.now(UTC) - timedelta(minutes=3)).isoformat()
    with pytest.raises(ValueError, match="time"):
        review.validate(evaluation, value)


def test_nonboolean_abstention_is_not_reviewable(evaluation):
    path = evaluation / "responses.jsonl"
    entries = review.rows(path)
    entries[0]["abstained"] = "false"
    path.write_text("\n".join(json.dumps(row) for row in entries))
    with pytest.raises(ValueError, match="boolean"):
        review.validate(evaluation, completed(evaluation))
