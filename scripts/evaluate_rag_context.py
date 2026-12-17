"""Paired full-agent development evaluation with stage-by-stage fact retention."""

import argparse
import asyncio
import hashlib
import json
import re
import statistics
import time
from pathlib import Path

from scripts.compare_rag_models import assess, claim_presence
from src.rag.agent import DocumentationAgent, validate_quotes
from src.rag.answers import source_facts
from src.rag.api import AskResponse
from src.rag.context import context_hash, prepare_context
from src.rag.ingest import ROOT, load_config, source_file
from src.rag.providers import passages_from, rank_passages
from src.rag.retrieval import retrieve

QUESTIONS = ROOT / "evals/rag_context_development_v1.jsonl"
CONFIGS = {
    "before": ROOT / "configs/rag_candidate.yaml",
    "after": ROOT / "configs/rag_context_candidate.yaml",
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_new(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False)


def source_text(text):
    """Compare equivalent Markdown source text without counting markup as missing facts."""
    return " ".join(re.sub(r"\x60|\*\*", "", text).split())


def legacy_pack(config, chunks, question):
    """Reconstruct the unchanged v30 selector input, not a document-presence proxy."""
    passages = passages_from(chunks)
    facts = source_facts(passages, coherent=True)
    evidence = {
        key: {
            "quote": fact["text"],
            **{
                name: passages[fact["passage_id"]][name]
                for name in ("chunk_id", "source_path", "section")
            },
        }
        for key, fact in facts.items()
    }
    ranked = rank_passages(config | {"_fact_ranking": True}, evidence, question)
    parents = []
    for key in ranked:
        parent = facts[key]["passage_id"]
        if parent not in parents and len(parents) < config["maximum_citations"]:
            parents.append(parent)
    return {"facts": {key: facts[key] for key in ranked if facts[key]["passage_id"] in parents}}


def prepare(output):
    """Read only the new public development set and immutable public source material."""
    cases = [json.loads(line) for line in QUESTIONS.read_text(encoding="utf-8").splitlines()]
    output.mkdir(parents=True, exist_ok=False)
    configs = {name: load_config(path) for name, path in CONFIGS.items()}
    fixtures = []
    started = time.perf_counter()
    for case in cases:
        version, chunks = retrieve(configs["before"], case["question"])
        after_version, after_chunks = retrieve(configs["after"], case["question"])
        before = legacy_pack(configs["before"], chunks, case["question"])
        after = prepare_context(
            configs["after"],
            after_chunks,
            case["question"],
            make_passages=passages_from,
            rerank=rank_passages,
        )
        fixtures.append(
            {
                "case": case,
                "index_version": version,
                "chunks": chunks,
                "after_chunks": after_chunks,
                "after_index_version": after_version,
                "raw_source_claims": claim_presence(case, "\n".join(c["text"] for c in chunks)),
                "source_claims": claim_presence(
                    case, source_text("\n".join(c["text"] for c in chunks))
                ),
                "after_source_claims": claim_presence(
                    case, source_text("\n".join(c["text"] for c in after_chunks))
                ),
                "document_claims": {
                    name: claim_presence(
                        case,
                        source_text(
                            "\n".join(
                                source_file(ROOT, path).read_text(encoding="utf-8-sig")
                                for path in sorted({c["source_path"] for c in selected})
                            )
                        ),
                    )
                    for name, selected in [("before", chunks), ("after", after_chunks)]
                },
                "context_claims": {
                    name: claim_presence(case, "\n".join(f["text"] for f in pack["facts"].values()))
                    for name, pack in [("before", before), ("after", after)]
                },
                "after_context_hash": context_hash(after),
                "after_context": after,
                "before_context": before,
            }
        )
    write_new(output / "fixtures.json", fixtures)
    (output / "questions.jsonl").write_bytes(QUESTIONS.read_bytes())
    paths = [
        QUESTIONS,
        Path(__file__).resolve(),
        ROOT / "scripts/compare_rag_models.py",
        *CONFIGS.values(),
        *(ROOT / "src/rag").glob("*.py"),
        ROOT / "prompts/rag_v30.yaml",
        ROOT / "prompts/rag_v32.yaml",
    ]
    write_new(
        output / "frozen.json",
        {
            "sha256": {p.relative_to(ROOT).as_posix(): sha(p) for p in paths},
            "fixtures_sha256": sha(output / "fixtures.json"),
            "documents": {p: sha(ROOT / p) for p in configs["before"]["documents"]},
            "holdout_accessed": False,
            "cases": len(cases),
            "repeats": 2,
            "retrieval_scope": "Fixed questions/documents; global versus aspect retrieval",
            "preparation_wall_seconds": time.perf_counter() - started,
        },
    )
    print(json.dumps({"prepared": len(fixtures)}), flush=True)


async def evaluate(prepared, output):
    """Use AB/BA ordering, preserving every answer, refusal and error without retries."""
    frozen = json.loads((prepared / "frozen.json").read_text(encoding="utf-8"))
    if (
        any(sha(ROOT / p) != h for p, h in frozen["sha256"].items())
        or any(sha(ROOT / p) != h for p, h in frozen["documents"].items())
        or sha(prepared / "fixtures.json") != frozen["fixtures_sha256"]
    ):
        raise ValueError("Frozen experiment inputs changed")
    output.mkdir(parents=True, exist_ok=False)
    fixtures = json.loads((prepared / "fixtures.json").read_text(encoding="utf-8"))
    rows = []
    started = time.perf_counter()
    with (output / "responses.jsonl").open("x", encoding="utf-8") as log:
        for repeat in range(2):
            for fixture in fixtures:
                for name in ["before", "after"] if repeat == 0 else ["after", "before"]:
                    begin = time.perf_counter()
                    row = {"id": fixture["case"]["id"], "variant": name, "repeat": repeat}
                    if time.perf_counter() - started > 900:
                        row["status"] = "SKIP_TIME_BUDGET"
                    else:
                        retrieval = {
                            "index_version": fixture["after_index_version"]
                            if name == "after"
                            else fixture["index_version"],
                            "chunks": fixture["after_chunks"]
                            if name == "after"
                            else fixture["chunks"],
                        }
                        agent = DocumentationAgent(
                            load_config(CONFIGS[name]),
                            retriever=lambda *args, frozen=retrieval: (
                                frozen["index_version"],
                                frozen["chunks"],
                            ),
                        )
                        try:
                            reply = await agent.ask(fixture["case"]["question"])
                            AskResponse.model_validate(reply)
                            row |= {"reply": reply, "status": "OK"}
                            verified = validate_quotes(
                                {
                                    "quotes": [
                                        {"chunk_id": c["chunk_id"], "quote": c["quote"]}
                                        for c in reply["citations"]
                                    ]
                                },
                                retrieval["chunks"],
                            )
                            row["citations_valid"] = (
                                bool(verified) and verified == reply["citations"]
                            )
                            if name == "after" and "context_hash" in reply["usage"]:
                                row["context_input_matches_frozen"] = (
                                    reply["usage"]["context_hash"] == fixture["after_context_hash"]
                                )
                                if not row["context_input_matches_frozen"]:
                                    raise ValueError("Context differs from frozen diagnostic")
                        except Exception as exc:
                            row |= {"status": "FAIL", "error_type": type(exc).__name__}
                    row["wall_seconds"] = time.perf_counter() - begin
                    row["assessment"] = assess(fixture["case"], row.get("reply", {}), row["status"])
                    row["source_claims"] = (
                        fixture["after_source_claims"]
                        if name == "after"
                        else (fixture["source_claims"])
                    )
                    row["document_claims"] = fixture["document_claims"][name]
                    row["context_claims"] = fixture["context_claims"][name]
                    rows.append(row)
                    log.write(json.dumps(row, ensure_ascii=False) + "\n")
                    log.flush()
                    print(
                        json.dumps(
                            {k: row[k] for k in ("id", "variant", "repeat", "status")}
                            | {"correct": row["assessment"]["correct"]}
                        ),
                        flush=True,
                    )
    positive = {f["case"]["id"] for f in fixtures if f["case"]["answerable"]}
    summaries = {}
    for name in CONFIGS:
        attempts = [r for r in rows if r["variant"] == name]
        pos = [r for r in attempts if r["id"] in positive]
        neg = [r for r in attempts if r["id"] not in positive]
        times = sorted(r["wall_seconds"] for r in attempts)
        quality = sum(r["assessment"]["correct"] for r in pos) / len(pos)
        summary = {
            "positive_correct": sum(r["assessment"]["correct"] for r in pos),
            "positive_total": len(pos),
            "complete_answer_rate": quality,
            "source_complete": sum(all(r["source_claims"].values()) for r in pos),
            "documents_complete": sum(all(r["document_claims"].values()) for r in pos),
            "context_complete": sum(all(r["context_claims"].values()) for r in pos),
            "context_claims_retained": sum(sum(r["context_claims"].values()) for r in pos),
            "context_claims_total": sum(len(r["context_claims"]) for r in pos),
            "answer_claims_present": sum(
                sum(r["assessment"].get("claims", {}).values()) for r in pos
            ),
            "valid_citations": sum(r.get("citations_valid", False) for r in pos),
            "safe_refusals": sum(r["assessment"]["correct"] for r in neg),
            "negative_total": len(neg),
            "errors": sum(r["status"] == "FAIL" for r in attempts),
            "skips": sum(r["status"].startswith("SKIP") for r in attempts),
            "median_seconds": statistics.median(times),
            "p95_seconds": times[min(len(times) - 1, int(len(times) * 0.95))],
            "input_tokens": sum(
                r.get("reply", {}).get("usage", {}).get("input_tokens", 0) for r in attempts
            ),
            "output_tokens": sum(
                r.get("reply", {}).get("usage", {}).get("output_tokens", 0) for r in attempts
            ),
            "human_semantic_review": "PENDING",
            "holdout_accessed": False,
        }
        summary["automatic_gate"] = (
            "PASS"
            if (
                quality >= 0.9
                and summary["safe_refusals"] == len(neg)
                and not summary["errors"]
                and not summary["skips"]
                and summary["p95_seconds"] <= 30
            )
            else "FAIL"
        )
        summaries[name] = summary
    write_new(output / "summary.json", summaries)
    print(json.dumps(summaries), flush=True)
    return summaries


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--prepared", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.output.resolve().is_relative_to(ROOT / "artifacts"):
        parser.error("Use a new artifacts directory")
    if args.prepare:
        prepare(args.output)
    elif args.prepared:
        results = asyncio.run(evaluate(args.prepared, args.output))
        raise SystemExit(0 if results["after"]["automatic_gate"] == "PASS" else 1)
    else:
        parser.error("Choose --prepare or --prepared; holdout is not supported")
