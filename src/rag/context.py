"""Bounded aspect-aware evidence selection and exact citation-window packing."""

import hashlib
import json
import re
from decimal import Decimal

from src.rag.answers import clean_answer, source_facts
from src.rag.providers import content_terms
from src.rag.retrieval import search_question, terms


def context_facts(passages):
    """Keep nested JSON leaves omitted by the legacy flat JSON parser."""
    facts = source_facts(passages, coherent=True)
    seen = {(f["passage_id"], f["text"]) for f in facts.values()}

    def leaves(value, path=""):
        if isinstance(value, dict):
            for key, child in value.items():
                yield from leaves(child, (path + "." if path else "") + key)
        elif isinstance(value, list):
            for child in value:
                yield from leaves(child, path)
        elif value is not None:
            rendered = str(value).lower() if isinstance(value, bool) else str(value)
            yield path + ": " + rendered

    for key, passage in passages.items():
        code = re.fullmatch(r"\s*\x60{3}json\s*(.*?)\s*\x60{3}\s*", passage["quote"], re.S)
        if not code:
            continue
        try:
            value = json.loads(code[1], parse_float=Decimal)
        except ValueError:
            continue
        for text in leaves(value):
            if (key, text) not in seen:
                facts[f"f{len(facts)}"] = {"passage_id": key, "text": text}
                seen.add((key, text))
    return facts


def context_hash(pack):
    """Identify exact public facts actually offered to the selector."""
    data = {"passages": pack["passages"], "facts": pack["facts"], "aspects": pack["aspects"]}
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def question_aspects(question):
    """Keep factual clauses; presentation requests must not displace evidence."""
    parts = re.split(r"[?;\n]+|,(?!\d)|\b(?:oraz|and|a także|plus)\b", question, flags=re.I)
    selected = [part.strip(" ,.") for part in parts if content_terms(part)]
    return list(dict.fromkeys(selected))[:6] or [question]


def prepare_context(config, context, question, *, make_passages, rerank):
    """Reserve coherent paragraphs for each aspect before filling the text budget."""
    limit = config.get("context_passages", 12)
    budget = config.get("generation_context_characters", 8000)
    if type(limit) is not int or not 4 <= limit <= 16:
        raise ValueError("Invalid passage budget")
    if type(budget) is not int or not 2000 <= budget <= 12000:
        raise ValueError("Invalid generation context budget")
    passages = make_passages(context)
    if not passages:
        return {"passages": {}, "facts": {}, "aspects": []}
    aspects = question_aspects(question)
    ranking_config = config | {"_fact_ranking": True, "generation_fact_limit": len(passages)}
    overall = rerank(ranking_config, passages, question)
    rankings = [rerank(ranking_config, passages, aspect) for aspect in aspects]
    selected, used = {}, 0

    def add(key):
        nonlocal used
        if key in selected or len(selected) >= limit:
            return
        size = len(passages[key]["quote"])
        if used + size <= budget:
            selected[key] = passages[key]
            used += size

    for rank in range(2):
        for ranking in rankings:
            if len(ranking) > rank:
                add(list(ranking)[rank])
    for key in overall:
        add(key)
    facts = context_facts(selected)
    return {
        "passages": selected,
        "facts": facts,
        "aspects": [
            {"question": aspect, "paragraphs": [key for key in ranking if key in selected][:2]}
            for aspect, ranking in zip(aspects, rankings, strict=True)
        ],
    }


def coverage_gaps(config, pack, question, selected):
    """Detect explicit missing anchors without claiming semantic completeness."""
    answer_text = " ".join(pack["facts"][key]["text"] for key in selected)
    chosen = set(terms(answer_text))
    missing = []
    for index, aspect in enumerate(pack["aspects"]):
        parents = set(aspect.get("paragraphs", []))
        relevant = {
            key: fact
            for key, fact in pack["facts"].items()
            if not parents or fact.get("passage_id") in parents
        }
        available = set(terms(" ".join(f["text"] for f in relevant.values())))
        query = content_terms(search_question(config, aspect["question"]))
        anchors = query & available
        # Ranked paragraphs guide retrieval; direct topic support elsewhere in
        # the authorized selection must not be hidden by that ranking.
        lexical_support = {word for word in query & chosen if not word.isdigit()}
        selected_parent = bool(parents) and any(key in relevant for key in selected)
        explicit_single_concept = len(query) == 1
        if anchors and (explicit_single_concept or not selected_parent) and not lexical_support:
            missing.append(f"aspect_{index}")
    return missing


def support_quote(fact, paragraph):
    """Narrow literal support without dropping conditions or inventing source text."""
    raw = " ".join(paragraph.split())
    target = " ".join(fact.split())
    if len(target) >= 15 and target in raw:
        return target
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż])", raw):
        try:
            if len(sentence) >= 15 and clean_answer(sentence) == target:
                return sentence
        except ValueError:
            continue
    return raw


def bind_citations(selected, facts, passages, chunks, *, maximum=3):
    """Cover every selected fact with <=3 exact source windows of <=1200 chars."""
    if type(maximum) is not int or not 1 <= maximum <= 3:
        raise ValueError("Invalid citation budget")
    selected = list(dict.fromkeys(selected))
    if not selected or len(selected) > 12:
        raise ValueError("Invalid evidence selection")
    candidates = {}
    for chunk in chunks:
        text = " ".join(chunk["text"].split())
        spans = set()
        for index, key in enumerate(selected):
            parent = passages[facts[key]["passage_id"]]
            if parent["source_path"] != chunk["source_path"]:
                continue
            if parent.get("section") and chunk.get("section") != parent["section"]:
                continue
            whole = " ".join(parent["quote"].split())
            quote = support_quote(facts[key]["text"], whole)
            for parent in re.finditer(re.escape(whole), text):
                for support in re.finditer(re.escape(quote), whole):
                    start = parent.start() + support.start()
                    spans.add((start, start + len(quote), index))
        by_end = sorted(spans, key=lambda span: span[1])
        for start in sorted({span[0] for span in spans}):
            mask = 0
            for offset, end, index in by_end:
                if end - start > 1200:
                    break
                if offset < start:
                    continue
                # Repeated occurrences are one fact, never a carry into the
                # bit of a different (possibly absent) fact.
                mask |= 1 << index
                if end - start < 15:
                    continue
                value = {"chunk_id": chunk["chunk_id"], "quote": text[start:end]}
                previous = candidates.get(mask)
                if previous is None or (len(value["quote"]), value["chunk_id"]) < (
                    len(previous["quote"]),
                    previous["chunk_id"],
                ):
                    candidates[mask] = value
    target = (1 << len(selected)) - 1
    states = {0: (0, [])}
    for _ in range(maximum):
        updated = dict(states)
        for mask, (cost, windows) in states.items():
            for cover, value in candidates.items():
                union = mask | cover
                if union == mask:
                    continue
                candidate = (cost + len(value["quote"]), windows + [value])
                if union not in updated or candidate[0] < updated[union][0]:
                    updated[union] = candidate
        states = updated
        if target in states:
            return states[target][1]
    raise ValueError("Selected evidence cannot fit the unchanged citation budget")
