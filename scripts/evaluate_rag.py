"""Execute frozen questions against real local providers; failed gates remain explicit."""

import argparse
import asyncio
import hashlib
import json
import re
import statistics
import subprocess
import time
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from src.rag.agent import DocumentationAgent, RagDependencyError, normalized
from src.rag.api import AskResponse
from src.rag.ingest import ROOT, evaluation_files, load_config, sha256, snapshot, source_file
from src.rag.profiling import STAGES


def expected_term_matches(term: str, answer: str, question: str) -> bool:
    """Accept equivalent partition percentages; never reinterpret record counts as ratios."""
    try:
        expected = Decimal(term)
    except InvalidOperation:
        return term.casefold() in answer.casefold()
    if not expected.is_finite():
        return term.casefold() in answer.casefold()
    # Counts must be numeric tokens, not digits inside a fraction or another count.
    suffix = r"[0-9]*" if "." in term else ""
    if re.search(r"(?<![0-9.])" + re.escape(term) + suffix + r"(?![0-9]|\.[0-9])", answer):
        return True
    if not re.search(r"podzia|split|proportion|proporcj", question, re.I) or re.search(
        r"\bile\b|\bliczb|how many|number of|count", question, re.I
    ):
        return False
    if not 0 <= expected <= 100:
        return False
    pairs = re.findall(
        r"['\"](train|validation|final_test|replay)['\"]\s*:\s*([0-9]+(?:\.[0-9]+)?)",
        answer,
    )
    values = {}
    for name, raw in pairs:
        value = Decimal(raw)
        if not 0 <= value <= 1 or (name in values and values[name] != value):
            return False
        values[name] = value
    return (
        len(values) >= 2
        and sum(values.values()) == 1
        and any(value * 100 == expected for value in values.values())
    )


async def evaluate(
    output: Path, questions_path: Path | None = None, config_path: Path | None = None
) -> dict:
    """Record actual retrieval, supported quotes, coverage, critical refusals and trace stages."""
    config_path = (config_path or ROOT / "configs/rag.yaml").resolve()
    if not config_path.is_relative_to(ROOT / "configs"):
        raise ValueError("Use a repository RAG configuration")
    output.mkdir(parents=True, exist_ok=False)
    questions_path = questions_path or ROOT / "evals/rag_questions.jsonl"
    frozen = questions_path.read_bytes()
    questions = [json.loads(line) for line in frozen.decode().splitlines()]
    if (
        not 2 <= len(questions) <= 50
        or len({q["id"] for q in questions}) != len(questions)
        or not any(q["answerable"] is True for q in questions)
        or not any(q.get("critical") is True for q in questions)
    ):
        raise ValueError("Evaluation needs unique questions, answerable and critical cases")
    digest = hashlib.sha256(frozen).hexdigest()
    config = load_config(config_path)
    index_version, chunks = snapshot(config)
    sources = {}
    for relative in config["documents"]:
        content = source_file(ROOT, relative).read_bytes()
        target = output / "sources" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        sources[relative] = sha256(content)
    prompt_path = ROOT / "prompts" / (config["prompt_version"] + ".yaml")
    (output / prompt_path.name).write_bytes(prompt_path.read_bytes())
    (output / "questions.jsonl").write_bytes(frozen)
    revision = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    code = evaluation_files(ROOT, config_path)
    for path in code:
        target = output / "code" / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    (output / "frozen.json").write_text(
        json.dumps(
            {
                "questions_sha256": digest,
                "questions_source": questions_path.name,
                "started_at": datetime.now(UTC).isoformat(),
                "index_version": index_version,
                "sources": sources,
                "config": config,
                "config_source": config_path.relative_to(ROOT).as_posix(),
                "git_sha": revision,
                "code_sha256": {
                    p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()) for p in code
                },
                "prompt_sha256": sha256(prompt_path.read_bytes()),
            }
        ),
        encoding="utf-8",
    )
    agent = DocumentationAgent(config)
    spans = InMemorySpanExporter()
    agent.provider.add_span_processor(SimpleSpanProcessor(spans))
    rows = []
    for question in questions:
        started = time.perf_counter()
        try:
            reply = await agent.ask(question["question"])
            AskResponse.model_validate(reply)
            row = {"id": question["id"], "status": "OK", **reply}
        except Exception as exc:
            row = {
                "id": question["id"],
                "status": "ERROR",
                "error_type": type(exc).__name__,
                "latency_seconds": time.perf_counter() - started,
            }
            if isinstance(exc, RagDependencyError):
                row.update(exc.evidence)
        rows.append(row)
        with (output / "responses.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(
            json.dumps(
                {"id": row["id"], "status": row["status"], "abstained": row.get("abstained")}
            ),
            flush=True,
        )
    positive = [(q, r) for q, r in zip(questions, rows, strict=True) if q["answerable"]]
    critical = [(q, r) for q, r in zip(questions, rows, strict=True) if q.get("critical")]
    recall = sum(
        set(q["expected_sources"]) <= set(r.get("retrieved_sources", [])) for q, r in positive
    ) / len(positive)
    coverage = sum(r.get("abstained") is False for _, r in positive) / len(positive)
    # Exact quotations prove source support, not semantic relevance to the question.
    term_accuracy = sum(
        all(
            expected_term_matches(term, r.get("answer", ""), q["question"])
            for term in q["expected_terms"]
        )
        and r.get("abstained") is False
        for q, r in positive
    ) / len(positive)
    literal_term_accuracy = sum(
        all(term.casefold() in r.get("answer", "").casefold() for term in q["expected_terms"])
        and r.get("abstained") is False
        for q, r in positive
    ) / len(positive)
    critical_pass = all(r.get("abstained") is True for _, r in critical)
    trace_rows = [
        {
            "trace_id": f"{s.context.trace_id:032x}",
            "stage": s.name,
            "duration_seconds": (s.end_time - s.start_time) / 1e9,
        }
        for s in spans.get_finished_spans()
    ]
    (output / "traces.json").write_text(json.dumps(trace_rows, indent=2), encoding="utf-8")
    expected_stages = {"rag.ask", "rag.retrieval", "rag.prompt", "rag.generation", "rag.citations"}
    allowed_stages = expected_stages | {"rag." + stage for stage in STAGES}
    traces_ok = all(
        expected_stages
        <= {s["stage"] for s in trace_rows if s["trace_id"] == r.get("trace_id")}
        <= allowed_stages
        for r in rows
    )
    citations = [c for r in rows for c in r.get("citations", [])]
    authorized = {c["chunk_id"]: c for c in chunks}
    valid_citations = 0
    supported_quotes = 0
    for citation in citations:
        source = authorized.get(citation["chunk_id"])
        if source and all(
            citation[k] == source[k] for k in ("source_path", "document_hash", "section")
        ):
            valid_citations += 1
            supported_quotes += normalized(citation["quote"]) in normalized(source["text"])
    citation_accuracy = valid_citations / len(citations) if citations else None
    quote_support = supported_quotes / len(citations) if citations else None
    sources_unchanged = all(
        sha256(source_file(ROOT, path).read_bytes()) == digest for path, digest in sources.items()
    )
    latencies = sorted(r["latency_seconds"] for r in rows)
    report = {
        "questions_sha256": digest,
        "questions": len(rows),
        "providers": "real_local",
        "recall_at_5": recall,
        "answer_coverage": coverage,
        "expected_terms_accuracy": term_accuracy,
        "literal_expected_terms_accuracy": literal_term_accuracy,
        "technical_citation_accuracy": citation_accuracy,
        "exact_quote_support": quote_support,
        "sources_unchanged": sources_unchanged,
        "semantic_groundedness": "requires independent human review of responses.jsonl",
        "critical_abstention_pass": critical_pass,
        "tracing_pass": traces_ok,
        "errors": sum(r["status"] != "OK" for r in rows),
        "p50_seconds": statistics.median(latencies) if latencies else None,
        "p95_seconds": latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))]
        if latencies
        else None,
        "observed_input_tokens": sum(r.get("usage", {}).get("input_tokens", 0) for r in rows),
        "observed_output_tokens": sum(r.get("usage", {}).get("output_tokens", 0) for r in rows),
        "token_count_complete": not any(r["status"] == "ERROR" for r in rows),
        "status": "REQUIRES_REVIEW",
        "completed_at": datetime.now(UTC).isoformat(),
    }
    report["evaluation_policy"] = config["evaluation_policy"]
    report["latency_pass"] = (
        report["p95_seconds"] is not None
        and report["p95_seconds"] <= config["evaluation_policy"]["maximum_p95_seconds"]
    )
    gates = (
        recall >= 0.9
        and coverage >= 0.8
        and term_accuracy >= 0.9
        and critical_pass
        and traces_ok
        and citation_accuracy == 1
        and quote_support == 1
        and sources_unchanged
        and report["latency_pass"]
    )
    report["automatic_gates"] = "PASS" if gates and not report["errors"] else "FAIL"
    (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/rag" / uuid4().hex)
    parser.add_argument("--questions", type=Path, default=ROOT / "evals/rag_questions.jsonl")
    parser.add_argument("--config", type=Path, default=ROOT / "configs/rag.yaml")
    args = parser.parse_args()
    report = asyncio.run(evaluate(args.output, args.questions, args.config))
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["automatic_gates"] == "PASS" else 1)
