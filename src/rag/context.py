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
    rankings = [
        overall if aspect == question else rerank(ranking_config, passages, aspect)
        for aspect in aspects
    ]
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


def _mentions_dimensions(words):
    return bool(words & {"row", "rows", "wiers"} and words & {"colum", "kolum"})


def _file_shape(text):
    return bool(
        re.search(r"\b\d+(?:[ ,]\d{3})*\s*[×x]\s*\d+\b", text, re.I)
        and re.search(r"\b(?:csv|tsv|dataset|table|tabela|zbiór)\b", text, re.I)
    )


def _support_terms(text):
    """Match bilingual evidence locally, without expanding retrieval or changing the answer."""
    words = set(terms(text))
    for pl, en in (("kalib", "calib"), ("dryf", "drift"), ("udzia", "fract")):
        if pl in words:
            words.add(en)
    return words


def _linked_evidence(pack, selected, topics):
    """Offer unique evidence from a selected section to the usual citation and answer checks."""
    facts, passages = pack["facts"], pack["passages"]
    parents = {facts[k]["passage_id"] for k in selected}
    words = set().union(*topics)
    chosen = _support_terms(" ".join(facts[k]["text"] for k in selected))

    def section(key):
        p = passages.get(key, {})
        return p.get("source_path"), p.get("section") or key

    sections = {section(key) for key in parents}
    related = {k: f for k, f in facts.items() if section(f["passage_id"]) in sections}
    extra = set()

    def unique(keys):
        if len(keys) == 1:
            extra.update(keys)

    if _mentions_dimensions(words):
        unique([k for k, f in related.items() if _file_shape(f["text"])])
    if "licen" in words:
        licence = re.compile(
            r"\b(?:CC[- ](?:BY|0)|SPDX|MIT License|Apache[- ]2|[AL]?GPL[- ])", re.I
        )
        unique([k for k, f in related.items() if licence.search(f["text"])])

    condition = re.compile(r"\b(?:must|shall|requires?|cannot|wymaga\w*|musi\w*|nie mogą)\b", re.I)
    digest = re.compile(r"\b(?:hash\w*|sha(?:-?\d+)?|checksum)\b", re.I)
    for aspect, topic in zip(pack["aspects"], topics, strict=True):
        anchors = {w for w in topic if len(w) >= 4 and w.isalpha()}
        if not anchors:
            continue
        qualifying, identifiers = [], {}
        for key, fact in related.items():
            text, parent = fact["text"], fact["passage_id"]
            found = _support_terms(text)
            if not found & anchors:
                continue
            if (
                parent in parents
                and topic & {"ident", "hash", "check"}
                and digest.search(text)
                and found & (anchors - chosen)
            ):
                identifiers.setdefault(parent, []).append(key)
            linked = sum(facts[k]["passage_id"] == parent for k in selected)
            if (
                linked
                and condition.search(text)
                and (
                    (found & (anchors - chosen) and len(found & words) >= 2)
                    or (linked >= 2 and topic & {"limit", "requi", "warun", "ogran"})
                )
            ):
                qualifying.append(key)
            elif (
                parent in aspect.get("paragraphs", [])
                and found & (anchors - chosen)
                and set(terms(text)[:1]) & (anchors - chosen)
                and topic & chosen
                and len(anchors) >= 2
                and re.search(r"\b(?:nie|not|never)\b", text, re.I)
            ):
                qualifying.append(key)
        unique(qualifying)
        for group in identifiers.values():
            unique(group)
    additions = [k for k in related if k in extra and k not in selected]
    if len(selected) + len(additions) <= 12:
        selected.extend(additions)


def complete_selection(pack, selected):
    """Offer the verifier a unique missing multi-term match from a ranked passage."""
    facts = pack["facts"]
    result = list(selected)
    passages = pack["passages"]
    sources = {passages[facts[key]["passage_id"]]["source_path"] for key in selected}
    chosen = set(terms(" ".join(facts[key]["text"] for key in selected)))
    topics = [content_terms(aspect["question"]) for aspect in pack["aspects"]]
    if len(topics) < 2 or not any(word.isalpha() for topic in topics for word in topic & chosen):
        return result
    for aspect, topic in zip(pack["aspects"], topics, strict=True):
        parents = aspect.get("paragraphs", [])
        missing = {term for term in topic - chosen if len(term) >= 4 and term.isalpha()}
        if len(missing) < 2:
            continue
        scores = {
            key: len(missing.intersection(terms(fact["text"])))
            for key, fact in facts.items()
            if fact["passage_id"] in parents
        }
        best = max(scores.values(), default=0)
        matches = [key for key, score in scores.items() if score == best]
        if best < 2 or len(matches) != 1 or len(result) >= 12:
            continue
        key = matches[0]
        if passages[facts[key]["passage_id"]]["source_path"] in sources:
            result.append(key)
            chosen.update(terms(facts[key]["text"]))
    _linked_evidence(pack, result, topics)
    return result


def _reported_scope(aspects, question, selected_texts):
    """Recognize a reported split only when a requested measure binds it to a value."""
    # A relative clause after a comma can separate the dataset from its results.
    # This is a coverage check only. Never change retrieval or erase other anchors.
    scope = set(terms("zbiór split podział dataset"))
    result = set(terms("wynik rezultat metryka result score metric"))
    reporting = set(
        terms(
            "zaznacz podano podaj obliczono uzyskano zmierzono raportowano jakim "
            "state identify specify report reported calculated measured used was were"
        )
    )
    candidates = {}
    for index, aspect in enumerate(aspects):
        words = content_terms(aspect["question"])
        if words & (scope | result) and words <= scope | result | reporting:
            candidates[index] = words
    requested = set().union(*candidates.values())
    if not (requested & scope and requested & result):
        return set()

    metrics = set(terms("AP AUC precision recall accuracy F1 RMSE MAE logloss"))
    metrics.intersection_update(terms(question))
    if not metrics:
        return set()
    split = (
        r"\b(?:on|na|dla|w)\s+(?:the\s+|zbiorze\s+|zbioru\s+)?"
        r"(?:train(?:ing)?|validation|test|walidac\w*|treningow\w*)\b"
    )
    value = r"(?<![\w.])(?!(?:19|20)\d{2}\b)\d+(?:[.,]\d+)?%?(?!\w)"
    for text in selected_texts:
        for clause in re.split(r"[;\n]|(?<=[.!?])\s+", text):
            if not metrics.intersection(terms(clause)):
                continue
            if re.search(split, clause, re.I) and re.search(value, clause):
                return set(candidates)
    return set()


def _asks_for_both_reasons(aspect):
    return content_terms(aspect["question"]) in (
        {"obie", "przyc"},
        {"oba", "powod"},
        {"both", "reaso"},
    )


def _structured_coverage(aspects, question, facts):
    """Recognize tabular notation only for the corresponding question components."""
    covered = set()
    axes = set(terms(question))
    if _mentions_dimensions(axes):
        if any(_file_shape(f["text"]) for f in facts):
            dimension = set(
                terms(
                    "state give dataset s data set rows row columns column "
                    "counts count liczba wierszy kolumn"
                )
            )
            for i, aspect in enumerate(aspects):
                topic = content_terms(aspect["question"])
                if topic & {"row", "rows", "wiers", "colum", "kolum"} and topic <= dimension:
                    covered.add(i)

    # Count distinct labelled explanations in a single table, never repeated prose.
    reasons = {}
    for fact in facts:
        match = re.fullmatch(r"([^:]+): (.+);\s*(?:Powód|Reason)=(.+)", fact["text"], re.I)
        if match:
            reasons.setdefault((fact["passage_id"], match[2]), {})[match[1]] = match[3]
    for labels in reasons.values():
        if len(set(labels.values())) < 2:
            continue
        if not any(content_terms(label) & axes for label in labels):
            continue
        for i, aspect in enumerate(aspects):
            if _asks_for_both_reasons(aspect):
                covered.add(i)
    return covered


def coverage_gaps(config, pack, question, selected):
    """Detect explicit missing anchors without claiming semantic completeness."""
    texts = [pack["facts"][key]["text"] for key in selected]
    chosen = _support_terms(" ".join(texts))
    covered_scope = _reported_scope(pack["aspects"], question, texts)
    covered_scope.update(
        _structured_coverage(pack["aspects"], question, [pack["facts"][key] for key in selected])
    )
    missing = []
    for index, aspect in enumerate(pack["aspects"]):
        if index in covered_scope:
            continue
        if _asks_for_both_reasons(aspect) and any(
            re.search(r";\s*(?:Powód|Reason)=", text, re.I) for text in texts
        ):
            missing.append(f"aspect_{index}")
            continue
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
