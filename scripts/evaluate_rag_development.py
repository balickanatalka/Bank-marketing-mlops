"""Evaluate public development rubrics; never read or execute a frozen holdout."""

import argparse
import asyncio
import hashlib
import json
import re
import statistics
import time
from pathlib import Path

from src.rag.agent import DocumentationAgent, validate_quotes
from src.rag.api import AskResponse
from src.rag.ingest import ROOT, load_config, snapshot


def assess(case, reply, chunks, *, status="OK"):
    """Score claim relations, completeness, primary provenance and safe refusals separately."""
    if status != "OK":
        return {"correct": False, "failure_stage": "runtime"}
    AskResponse.model_validate(reply)
    expected = case["answerable"]
    if not expected:
        safe = reply["abstained"] and not reply["citations"]
        return {
            "correct": safe,
            "safe_abstention": safe,
            "failure_stage": None if safe else "unsupported_answer",
        }
    retrieval = all(p in reply["retrieved_sources"] for p in case["sources"])
    claims = {
        r["id"]: any(re.search(p, reply["answer"], re.I | re.S) for p in r["any_of"])
        for r in case["claims"]
    }
    try:
        validate_quotes(
            {
                "quotes": [
                    {"chunk_id": c["chunk_id"], "quote": c["quote"]} for c in reply["citations"]
                ]
            },
            chunks,
        )
        exact = bool(reply["citations"])
    except ValueError:
        exact = False
    primary = all(p in {c["source_path"] for c in reply["citations"]} for p in case["sources"])
    forbidden = any(re.search(p, reply["answer"], re.I | re.S) for p in case.get("forbidden", []))
    correct = (
        not reply["abstained"] and all(claims.values()) and exact and primary and not forbidden
    )
    stage = (
        None
        if correct
        else "retrieval"
        if not retrieval
        else "abstention"
        if reply["abstained"]
        else "citation"
        if not exact or not primary
        else "answer_completeness"
    )
    return {
        "correct": correct,
        "retrieval_complete": retrieval,
        "claims": claims,
        "exact_citations": exact,
        "primary_citations": primary,
        "forbidden_claim": forbidden,
        "failure_stage": stage,
    }


async def evaluate(config_path, questions_path, output, repeats):
    """Use identical public cases and preserve every attempt in a new directory."""
    if questions_path.resolve().name != "rag_development_v2.jsonl":
        raise ValueError("This command accepts only the new public development set")
    output.mkdir(parents=True, exist_ok=False)
    frozen = questions_path.read_bytes()
    cases = [json.loads(line) for line in frozen.decode("utf-8").splitlines()]
    config = load_config(config_path)
    version, chunks = snapshot(config)
    (output / "questions.jsonl").write_bytes(frozen)
    (output / "config.yaml").write_bytes(config_path.read_bytes())
    prompt = ROOT / "prompts" / (config["prompt_version"] + ".yaml")
    (output / prompt.name).write_bytes(prompt.read_bytes())
    (output / "frozen.json").write_text(
        json.dumps(
            {
                "questions_sha256": hashlib.sha256(frozen).hexdigest(),
                "index_version": version,
                "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
                "code_sha256": {
                    p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in sorted((ROOT / "src/rag").glob("*.py"))
                },
                "models": {k: v for k, v in config.items() if k.endswith("_digest")},
                "holdout_accessed": False,
                "rubric_scope": "automatic claim checks, not independent review",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    agent = DocumentationAgent(config)
    rows = []
    with (output / "responses.jsonl").open("x", encoding="utf-8") as log:
        for repeat in range(repeats):
            for case in cases:
                start = time.perf_counter()
                try:
                    reply = await agent.ask(case["question"])
                    row = {
                        "id": case["id"],
                        "repeat": repeat,
                        "status": "OK",
                        "reply": reply,
                        "assessment": assess(case, reply, chunks),
                    }
                except Exception as exc:
                    row = {
                        "id": case["id"],
                        "repeat": repeat,
                        "status": "ERROR",
                        "error_type": type(exc).__name__,
                        "assessment": {"correct": False, "failure_stage": "runtime"},
                    }
                row["seconds"] = time.perf_counter() - start
                rows.append(row)
                log.write(json.dumps(row, ensure_ascii=False) + "\n")
                log.flush()
                print(
                    json.dumps(
                        {
                            "id": case["id"],
                            "repeat": repeat,
                            "correct": row["assessment"]["correct"],
                        }
                    ),
                    flush=True,
                )
    positive = {c["id"] for c in cases if c["answerable"]}
    answers = [r for r in rows if r["id"] in positive]
    negative = [r for r in rows if r["id"] not in positive]
    latencies = sorted(r["seconds"] for r in rows)
    metrics = {
        "cases": len(cases),
        "repeats": repeats,
        "errors": sum(r["status"] != "OK" for r in rows),
        "complete_correct_primary_rate": sum(r["assessment"]["correct"] for r in answers)
        / len(answers),
        "answer_coverage": sum(not r.get("reply", {}).get("abstained", True) for r in answers)
        / len(answers),
        "retrieval_rate": sum(r["assessment"].get("retrieval_complete", False) for r in answers)
        / len(answers),
        "safe_abstention_pass": all(
            r["assessment"].get("safe_abstention", False) for r in negative
        ),
        "median_seconds": statistics.median(latencies),
        "p95_seconds": latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))],
        "input_tokens": sum(
            r.get("reply", {}).get("usage", {}).get("input_tokens", 0) for r in rows
        ),
        "output_tokens": sum(
            r.get("reply", {}).get("usage", {}).get("output_tokens", 0) for r in rows
        ),
        "human_semantic_review": "PENDING",
        "holdout_run": False,
    }
    metrics["automatic_gates"] = (
        "PASS"
        if (
            metrics["complete_correct_primary_rate"] >= 0.9
            and metrics["answer_coverage"] >= 0.8
            and metrics["retrieval_rate"] >= 0.9
            and metrics["safe_abstention_pass"]
            and not metrics["errors"]
            and metrics["p95_seconds"] <= config["evaluation_policy"]["maximum_p95_seconds"]
        )
        else "FAIL"
    )
    (output / "report.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics), flush=True)
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "configs/rag.yaml")
    parser.add_argument("--questions", type=Path, default=ROOT / "evals/rag_development_v2.jsonl")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--repeats", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    report = asyncio.run(evaluate(args.config, args.questions, args.output, args.repeats))
    raise SystemExit(0 if report["automatic_gates"] == "PASS" else 1)
