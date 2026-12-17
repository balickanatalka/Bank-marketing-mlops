"""Local Microsoft Agent Framework adapter with no tools or persisted conversation."""

import math
import re
from collections import OrderedDict
from threading import Lock

from src.rag.ingest import embed, sha256, strip_frontmatter, verify_models
from src.rag.profiling import timed
from src.rag.retrieval import STOP_WORDS, hinted_sources, hybrid_rank, search_question, terms

_VECTOR_CACHE = OrderedDict()
_VECTOR_LOCK = Lock()


def content_terms(text):
    """Exclude navigation and presentation requests from factual query coverage."""
    navigation = set(
        terms(
            "project documentation document lesson section information source table "
            "projekt dokument dokumentacja zajęcia sekcja informacja źródło tabela "
            "te ten ile podaj opisz pokaż skąd gdzie kiedy czym "
            "tell explain describe provide list show"
            " odpowiedz krótko szczegółowo zwięźle wymień wyjaśnij dlaczego "
            "answer briefly detailed concise English Polish polsku angielsku wskaż"
        )
    )
    return set(terms(text)) - navigation - STOP_WORDS


def substantive_support(config: dict, question: str, quotes: list[str]) -> bool:
    """Reject quotations sharing only navigation words; semantic verification remains required."""
    query = content_terms(search_question(config, question))
    return bool(query & set(terms("\n".join(quotes))))


def requested_hash_matches(question: str, quote: str) -> bool:
    """Require a dataset checksum to identify data beside the digest, not a code hash."""
    query = set(terms(question))
    if not ({"sha", "hash", "check", "sum"} & query) or not (
        {"danyc", "dane", "data", "datas", "raw"} & query
    ):
        return True
    lines = quote.splitlines()
    for index, line in enumerate(lines):
        if not re.search(r"(?<![a-fA-F0-9])[a-fA-F0-9]{64}(?![a-fA-F0-9])", line):
            continue
        label = line
        if re.fullmatch(r"\s*`?[a-fA-F0-9]{64}`?[.,]?\s*", line) and index:
            label = lines[index - 1] + " " + line
        if {"danyc", "dane", "data", "datas", "raw", "addit"} & set(terms(label)):
            return True
    return False


@timed("passage_preparation")
def passages_from(context: list[dict]) -> dict:
    """Keep wrapped sentences and table rows together instead of selecting arbitrary lines."""
    passages = {}
    for chunk in context:
        for paragraph in re.split(r"\n\s*\n", strip_frontmatter(chunk["text"])):
            # Oversized tables/paragraphs use complete lines, then complete sentences.
            parts = []
            buffer = []
            for line in paragraph.splitlines():
                if buffer and sum(len(value) + 1 for value in buffer) + len(line) > 1100:
                    parts.append("\n".join(buffer))
                    buffer = []
                buffer.append(line)
            if buffer:
                parts.append("\n".join(buffer))
            for part in parts:
                values = [part] if len(part) <= 1100 else re.split(r"(?<=[.!?])\s+", part)
                for value in values:
                    value = value.strip()
                    heading_only = bool(re.fullmatch(r"#{1,6} [^\n]+", value))
                    if 15 <= len(value) <= 1100 and not heading_only:
                        passages[f"p{len(passages)}"] = {
                            "chunk_id": chunk["chunk_id"],
                            "quote": value,
                            "source_path": chunk.get("source_path", ""),
                            "section": chunk.get("section", ""),
                        }
    # Overlapping index chunks can repeat or truncate the same public paragraph.
    # Keep the complete authorized quotation instead of spending the budget on copies.
    selected = {}
    for key, passage in passages.items():
        normalized = " ".join(passage["quote"].split())
        duplicates = [
            other
            for other in selected
            if selected[other]["source_path"] == passage["source_path"]
            and normalized in " ".join(selected[other]["quote"].split())
        ]
        if duplicates:
            continue
        for other in list(selected):
            if (
                selected[other]["source_path"] == passage["source_path"]
                and " ".join(selected[other]["quote"].split()) in normalized
            ):
                del selected[other]
        selected[key] = passage
    return selected


@timed("passage_rerank")
def rank_passages(config: dict, passages: dict, question: str) -> dict:
    """Rerank public source paragraphs; cache only document embeddings, never questions."""
    preferred = hinted_sources(config, question)
    if preferred and not config.get("soft_source_hints", False):
        # An explicit document request must not substitute a different process's thresholds.
        passages = {
            key: value for key, value in passages.items() if value.get("source_path") in preferred
        }
    passages = {
        key: value
        for key, value in passages.items()
        if requested_hash_matches(question, value["quote"])
    }
    if not passages:
        return {}
    texts = {key: value["section"] + "\n" + value["quote"] for key, value in passages.items()}
    keys = {key: (config["embedding_digest"], sha256(text.encode())) for key, text in texts.items()}
    with _VECTOR_LOCK:
        vectors = {key: _VECTOR_CACHE.get(cache_key) for key, cache_key in keys.items()}
    missing = [key for key, value in vectors.items() if value is None]
    for start in range(0, len(missing), 16):
        batch = missing[start : start + 16]
        values = embed(config, [texts[key] for key in batch])
        with _VECTOR_LOCK:
            for key, value in zip(batch, values, strict=True):
                vectors[key] = value
                _VECTOR_CACHE[keys[key]] = value
            while len(_VECTOR_CACHE) > 1024:
                _VECTOR_CACHE.popitem(last=False)
    search_text = search_question(config, question)
    query = embed(config, [search_text])[0]
    query_norm = math.sqrt(sum(x * x for x in query))
    ranked = []
    for key, passage in passages.items():
        vector = vectors[key]
        norm = query_norm * math.sqrt(sum(x * x for x in vector))
        if not math.isfinite(norm) or norm <= 0 or len(query) != len(vector):
            raise ValueError("Invalid paragraph embedding")
        similarity = sum(a * b for a, b in zip(query, vector, strict=True)) / norm
        ranked.append({**passage, "chunk_id": key, "text": passage["quote"], "score": similarity})
    ordered = hybrid_rank(ranked, search_text)
    if config.get("_fact_ranking"):
        return {
            row["chunk_id"]: passages[row["chunk_id"]]
            for row in ordered[: config.get("generation_fact_limit", 24)]
        }
    query_terms = set(terms(question))
    strict = [
        set(terms(entity))
        for entity in config.get("strict_query_entities", [])
        if set(terms(entity)) <= query_terms
    ]
    if strict:
        # Restrict process thresholds; ordinary concepts must retain related feature evidence.
        ordered = [
            row
            for row in ordered
            if any(anchor <= set(terms(row["text"] + " " + row["section"])) for anchor in strict)
        ]
    limit = config.get("generation_passages", 12)
    selected, counts, anchored = [], {}, set()
    # Multi-part questions need evidence for each substantive clause, not only
    # repeated high-ranking paragraphs about the first topic.
    if not config.get("_single_aspect"):
        aspects = [
            part for part in re.split(r"(?<=[.!?])\s+", question) if len(content_terms(part)) >= 2
        ]
        if len(aspects) > 1:
            for aspect in aspects[:3]:
                one = rank_passages(
                    config | {"_single_aspect": True, "generation_passages": 1}, passages, aspect
                )
                for key in one:
                    if key not in selected and len(selected) < limit:
                        selected.append(key)
                        anchored.add(key)
                        source = passages[key].get("source_path", "")
                        counts[source] = counts.get(source, 0) + 1
    # Reserve representation for each retrieved document before filling remaining slots.
    for per_document in (1, 2):
        for row in ordered:
            key, source = row["chunk_id"], row.get("source_path", "")
            if (
                len(selected) < limit
                and key not in selected
                and counts.get(source, 0) < per_document
            ):
                selected.append(key)
                counts[source] = counts.get(source, 0) + 1
    for row in ordered:
        if len(selected) < limit and row["chunk_id"] not in selected:
            selected.append(row["chunk_id"])
    return {key: passages[key] | {"question_aspect": key in anchored} for key in selected}


async def generate_answer(config: dict, prompt: dict, context: list[dict], question: str):
    """Generate a grounded answer through the isolated two-pass local adapter."""
    if config.get("context_policy") not in {None, "balanced_v1"}:
        raise ValueError("Invalid context policy")
    if config.get("context_policy") == "balanced_v1":
        from src.rag.contextual import generate_contextual as generate
    elif config.get("answer_policy") == "evidence_v2":
        from src.rag.grounded import generate_grounded as generate
    else:
        from src.rag.generation import generate

    return await generate(
        config,
        prompt,
        context,
        question,
        verify_models=verify_models,
        make_passages=passages_from,
        rerank=rank_passages,
        supported=substantive_support,
    )
