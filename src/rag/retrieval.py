"""Server-side authorization and freshness checks before any content reaches the LLM."""

import math
import re
import unicodedata
from collections import Counter
from pathlib import Path

from src.rag.ingest import ROOT, embed, sha256, snapshot, source_file
from src.rag.profiling import measure, timed

STOP_WORDS = set(
    "a i o w z na do od po co jak jaki jaka jakie jakich jakiego jest sa sie czy "
    "oraz dla przez przy ten ta to tego tej tych ktory ktora ktore ktorych "
    "the a an is are of to in on and or how what which does do".split()
)


def terms(text: str) -> list[str]:
    """Normalize accents and use a light prefix stem for Polish/English technical prose."""
    text = "".join(
        c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c)
    )
    text = text.replace("ł", "l")
    return [
        word[:5] if len(word) > 5 and not word.isdigit() else word
        for word in re.findall(r"[a-z0-9]+", text)
        if word not in STOP_WORDS
    ]


def search_question(config: dict, question: str) -> str:
    """Expand declared bilingual technical aliases, preserving the original user question."""
    query = set(terms(question))
    aliases = [
        alias
        for name, values in config.get("query_aliases", {}).items()
        if set(terms(name)) <= query
        for alias in values
    ]
    return " ".join([question, *aliases])


def hinted_sources(config: dict, question: str) -> set[str]:
    """Resolve repository-owned document hints without accepting caller-supplied paths."""
    return {
        path
        for path, aliases in config.get("source_hints", {}).items()
        if any(
            re.search(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", question, re.I)
            for alias in aliases
        )
    }


def hybrid_rank(chunks: list[dict], question: str) -> list[dict]:
    """Fuse exact dense search and BM25 with fixed RRF k=60; never use evaluation labels."""
    if not chunks:
        return []
    query = set(terms(question))
    counts = [
        Counter(terms(c["text"] + " " + c["section"] + " " + c["source_path"])) for c in chunks
    ]
    lengths = [sum(count.values()) for count in counts]
    average_length = sum(lengths) / len(lengths) or 1
    frequencies = {word: sum(word in count for count in counts) for word in query}
    lexical = []
    for count, length in zip(counts, lengths, strict=True):
        score = 0.0
        for word in query:
            frequency = count[word]
            idf = math.log(1 + (len(chunks) - frequencies[word] + 0.5) / (frequencies[word] + 0.5))
            score += (
                idf * frequency * 2.2 / (frequency + 1.2 * (0.25 + 0.75 * length / average_length))
            )
        lexical.append(score)
    dense_order = sorted(
        range(len(chunks)), key=lambda i: (-chunks[i]["score"], chunks[i]["chunk_id"])
    )
    lexical_order = sorted(range(len(chunks)), key=lambda i: (-lexical[i], chunks[i]["chunk_id"]))
    fused = {i: 1 / (60 + rank) for rank, i in enumerate(dense_order, 1)}
    for rank, i in enumerate(lexical_order, 1):
        if lexical[i] > 0:
            fused[i] += 1 / (60 + rank)
    order = sorted(fused, key=lambda i: (-fused[i], -lexical[i], chunks[i]["chunk_id"]))
    return [{**chunks[i], "retrieval_score": fused[i]} for i in order]


@timed("context_expansion")
def expand_context(seeds: list[dict], eligible: list[dict], budget: int) -> list[dict]:
    """Expand only already-authorized parent documents, bounded by a fixed text budget."""
    selected = list(seeds)
    paths = {c["source_path"] for c in seeds}
    seen = {c["chunk_id"] for c in seeds}
    used = sum(len(c["text"]) for c in selected)
    if used > budget:
        raise ValueError("Seed context exceeds declared budget")
    for chunk in sorted(
        eligible, key=lambda c: (c["source_path"], c["section_start_line"], c["offset"])
    ):
        if (
            chunk["source_path"] in paths
            and chunk.get("scope") == "public"
            and chunk.get("status") == "current"
            and chunk["chunk_id"] not in seen
            and used + len(chunk["text"]) <= budget
        ):
            selected.append(chunk)
            seen.add(chunk["chunk_id"])
            used += len(chunk["text"])
    return selected


def retrieve(
    config: dict, question: str, root: Path = ROOT, *, single_aspect=False
) -> tuple[str, list[dict]]:
    """Only public, current allowlisted sources are eligible; body-supplied roles do not exist."""
    if config.get("context_policy") == "balanced_v1" and not single_aspect:
        from src.rag.retrieval_context import retrieve_balanced

        return retrieve_balanced(
            config, question, lambda query: retrieve(config, query, root, single_aspect=True)
        )
    from qdrant_client import QdrantClient, models

    version, current = snapshot(config, root)
    search_text = search_question(config, question)
    # Match the entire expected payload, not just a user-controlled source path/hash.
    authorized = {chunk["chunk_id"]: chunk for chunk in current}
    client = QdrantClient(url=config["qdrant_url"], timeout=30, trust_env=False)
    try:
        if config.get("answer_policy") == "evidence_v2":
            actual = client.count("bank_rag_" + version, exact=True).count
            if type(actual) is not int or actual != len(current):
                raise ValueError("Incomplete documentation index")
        query = embed(config, [search_text])[0]
        with measure("qdrant_search"):
            results = client.query_points(
                "bank_rag_" + version,
                query=query,
                query_filter=models.Filter(
                    must=[
                        models.FieldCondition(key="scope", match=models.MatchValue(value="public")),
                        models.FieldCondition(
                            key="status", match=models.MatchValue(value="current")
                        ),
                        models.FieldCondition(
                            key="source_path", match=models.MatchAny(any=config["documents"])
                        ),
                    ]
                ),
                limit=min(len(current), 200),
                search_params=models.SearchParams(exact=True),
                with_payload=True,
            ).points
    finally:
        client.close()
    eligible = []
    with measure("context_validation"):
        for result in results:
            chunk = authorized.get(str(result.id))
            if (
                chunk is None
                or not isinstance(result.payload, dict)
                or not math.isfinite(result.score)
                or any(result.payload.get(k) != v for k, v in chunk.items())
            ):
                continue
            if (
                sha256(source_file(root, chunk["source_path"]).read_bytes())
                != chunk["document_hash"]
            ):
                continue
            eligible.append({**chunk, "score": result.score})
    selected, seen = [], set()
    seeds = [c for c in eligible if c["score"] >= config["minimum_score"]]
    preferred = hinted_sources(config, question)
    ordered = hybrid_rank(seeds, search_text)
    ordered.sort(key=lambda chunk: chunk["source_path"] not in preferred)
    for chunk in ordered:
        if chunk["source_path"] in seen:
            continue
        selected.append(chunk)
        seen.add(chunk["source_path"])
        if len(selected) == config["top_k"]:
            break
    return version, expand_context(selected, eligible, config.get("context_characters", 24000))
