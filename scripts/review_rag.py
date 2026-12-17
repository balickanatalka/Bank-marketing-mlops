"""Prepare and validate independent semantic review, bound to exact RAG evaluation evidence."""

import argparse
import json
import math
from datetime import UTC, datetime
from pathlib import Path

from src.lifecycle_artifacts import write_new
from src.rag.ingest import ROOT, evaluation_files, load_config, sha256, snapshot, source_file


def saved_file(evaluation: Path, folder: str, relative: str) -> Path:
    """Constrain even a malformed evaluation manifest to its own evidence directory."""
    name = Path(relative)
    target = (evaluation / folder / name).resolve(strict=True)
    if name.is_absolute() or ".." in name.parts or not target.is_relative_to(evaluation.resolve()):
        raise ValueError("Invalid evaluation evidence path")
    return target


def rows(path: Path) -> list[dict]:
    """Read immutable evaluator JSONL; duplicate IDs cannot contribute to acceptance."""
    result = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if not result or len({r["id"] for r in result}) != len(result):
        raise ValueError("Missing or duplicate review rows")
    return result


def config_location(frozen: dict) -> Path:
    """Bind candidate review to its explicit repository config, without changing the default app."""
    relative = Path(frozen.get("config_source", "configs/rag.yaml"))
    path = (ROOT / relative).resolve()
    if (
        relative.is_absolute()
        or ".." in relative.parts
        or not path.is_relative_to(ROOT / "configs")
    ):
        raise ValueError("Invalid review configuration path")
    return path


def binding(evaluation: Path) -> dict:
    """Hash the evaluator output, frozen policy, questions, traces and executable snapshots."""
    frozen = json.loads((evaluation / "frozen.json").read_text(encoding="utf-8"))
    expected_code = {
        p.relative_to(ROOT).as_posix() for p in evaluation_files(ROOT, config_location(frozen))
    }
    if (
        set(frozen["sources"]) != set(frozen["config"]["documents"])
        or set(frozen["code_sha256"]) != expected_code
    ):
        raise ValueError("Incomplete review source/executable manifest")
    for relative, expected in frozen["sources"].items():
        if sha256(saved_file(evaluation, "sources", relative).read_bytes()) != expected:
            raise ValueError("Saved review source integrity mismatch")
    for relative, expected in frozen["code_sha256"].items():
        if sha256(saved_file(evaluation, "code", relative).read_bytes()) != expected:
            raise ValueError("Saved evaluation code integrity mismatch")
    if sha256((evaluation / "questions.jsonl").read_bytes()) != frozen["questions_sha256"]:
        raise ValueError("Frozen questions integrity mismatch")
    prompt = saved_file(evaluation, "", frozen["config"]["prompt_version"] + ".yaml")
    if sha256(prompt.read_bytes()) != frozen["prompt_sha256"]:
        raise ValueError("Frozen prompt integrity mismatch")
    return {
        "files_sha256": {
            name: sha256((evaluation / name).read_bytes())
            for name in (
                "frozen.json",
                "report.json",
                "responses.jsonl",
                "questions.jsonl",
                "traces.json",
            )
        },
        "index_version": frozen["index_version"],
        "questions_sha256": frozen["questions_sha256"],
        "sources": frozen["sources"],
        "code_sha256": frozen["code_sha256"],
        "prompt_sha256": frozen["prompt_sha256"],
        "config": frozen["config"],
    }


def template(evaluation: Path) -> dict:
    """Leave every human judgment unset; generating this template grants no acceptance."""
    return {
        "schema_version": 1,
        "status": "PENDING",
        "binding": binding(evaluation),
        "reviewer": {"name": None, "independent_review_declared": None, "reviewed_at": None},
        "reviews": [
            {
                "id": row["id"],
                "response_sha256": sha256(json.dumps(row, sort_keys=True).encode()),
                "all_material_claims_supported": None,
                "answers_question": None,
                "correct_abstention": None,
                "notes": "",
            }
            for row in rows(evaluation / "responses.jsonl")
        ],
    }


def validate(evaluation: Path, review: dict) -> dict:
    """Require complete human declarations and current evidence; never infer approval.

    Reviewer identity and independence are declarations, not cryptographic proof.
    The student must obtain the actual review; this function checks its integrity
    and applies the policy fixed before evaluation.
    """
    expected = template(evaluation)
    if review["schema_version"] != 1 or review["binding"] != expected["binding"]:
        raise ValueError("Review evidence binding mismatch")
    report = json.loads((evaluation / "report.json").read_text(encoding="utf-8"))
    policy = expected["binding"]["config"]["evaluation_policy"]
    p95 = report.get("p95_seconds")
    if (
        report["automatic_gates"] != "PASS"
        or report.get("latency_pass") is not True
        or report.get("evaluation_policy") != policy
        or type(p95) not in (int, float)
        or not math.isfinite(p95)
        or not 0 <= p95 <= policy["maximum_p95_seconds"]
    ):
        raise ValueError("Automatic quality and latency gates must pass before acceptance")
    if review["status"] != "REVIEWED":
        raise ValueError("Independent semantic review is still pending")
    reviewer = review["reviewer"]
    if (
        not isinstance(reviewer["name"], str)
        or not reviewer["name"].strip()
        or reviewer["independent_review_declared"] is not True
    ):
        raise ValueError("Named independent reviewer declaration required")
    reviewed_at = datetime.fromisoformat(reviewer["reviewed_at"])
    completed_at = datetime.fromisoformat(report["completed_at"])
    if (
        reviewed_at.tzinfo is None
        or completed_at.tzinfo is None
        or not completed_at <= reviewed_at <= datetime.now(UTC)
    ):
        raise ValueError("Review time must follow evaluation and cannot be in the future")
    frozen = json.loads((evaluation / "frozen.json").read_text(encoding="utf-8"))
    config = load_config(config_location(frozen)) if "config_source" in frozen else load_config()
    if config != expected["binding"]["config"]:
        raise ValueError("RAG configuration changed since evaluation")
    if snapshot(config, root=ROOT)[0] != expected["binding"]["index_version"]:
        raise ValueError("Reviewed index does not match the current source snapshot")
    for relative, digest in expected["binding"]["sources"].items():
        if sha256(source_file(ROOT, relative).read_bytes()) != digest:
            raise ValueError("Current RAG sources differ from the reviewed snapshot")
    for relative, digest in expected["binding"]["code_sha256"].items():
        if sha256((ROOT / relative).read_bytes()) != digest:
            raise ValueError("RAG executable code changed since evaluation")
    prompt = ROOT / "prompts" / (config["prompt_version"] + ".yaml")
    if sha256(prompt.read_bytes()) != expected["binding"]["prompt_sha256"]:
        raise ValueError("Current prompt differs from the reviewed prompt")
    reviews = review["reviews"]
    if len(reviews) != len(expected["reviews"]) or len({r["id"] for r in reviews}) != len(reviews):
        raise ValueError("Incomplete or duplicate human judgments")
    by_id = {r["id"]: r for r in reviews}
    if set(by_id) != {r["id"] for r in expected["reviews"]}:
        raise ValueError("Unexpected or missing reviewed response")
    questions = {q["id"]: q for q in rows(evaluation / "questions.jsonl")}
    responses = {r["id"]: r for r in rows(evaluation / "responses.jsonl")}
    if set(questions) != set(responses):
        raise ValueError("Questions and responses do not align")
    if any(
        r.get("status") != "OK" or type(r.get("abstained")) is not bool for r in responses.values()
    ):
        raise ValueError("Every reviewed response must be successful and have a boolean abstention")
    grounded, relevant, answered = 0, 0, 0
    refusals_ok = True
    for item in expected["reviews"]:
        judgment, response = by_id[item["id"]], responses[item["id"]]
        if judgment["response_sha256"] != item["response_sha256"]:
            raise ValueError("Human judgment refers to another response")
        if response["abstained"]:
            if type(judgment["correct_abstention"]) is not bool:
                raise ValueError("Every abstention needs an explicit judgment")
            refusals_ok &= judgment["correct_abstention"] is True
        else:
            if any(
                type(judgment[key]) is not bool
                for key in (
                    "all_material_claims_supported",
                    "answers_question",
                )
            ):
                raise ValueError("Every answer needs complete semantic judgments")
            answered += 1
            grounded += judgment["all_material_claims_supported"]
            relevant += judgment["answers_question"]
        if questions[item["id"]].get("critical") and not response["abstained"]:
            refusals_ok = False
    if not answered:
        raise ValueError("No substantive answers available for semantic review")
    groundedness, relevance = grounded / answered, relevant / answered
    policy = config["evaluation_policy"]
    accepted = (
        groundedness >= policy["minimum_groundedness"]
        and relevance >= policy["minimum_relevance"]
        and refusals_ok
    )
    return {
        "status": "PASS" if accepted else "REJECT",
        "binding": expected["binding"],
        "semantic_groundedness": groundedness,
        "semantic_relevance": relevance,
        "correct_abstentions": refusals_ok,
        "reviewed_answers": answered,
        "review_sha256": sha256(json.dumps(review, sort_keys=True).encode()),
        "reviewer_identity_independently_verified": False,
    }


def main() -> None:
    """Write new review artifacts; pending or rejected judgments cannot grant acceptance."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["template", "validate"])
    parser.add_argument("--evaluation", required=True, type=Path)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not args.output.resolve().is_relative_to((ROOT / "artifacts").resolve()):
        parser.error("Keep review identity and evidence in ignored artifacts")
    if args.action == "template":
        result = template(args.evaluation)
    else:
        if args.review is None:
            parser.error("--review required for validation")
        result = validate(args.evaluation, json.loads(args.review.read_text(encoding="utf-8")))
    write_new(args.output, result)
    print(json.dumps({"status": result["status"], "output": str(args.output)}))
    if args.action == "validate" and result["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
