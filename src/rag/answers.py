"""Validate concise answer text separately from exact, source-bound citation evidence."""

import json
import re
from decimal import Decimal, InvalidOperation


def response_style(question):
    """Adapt to the requested detail; do not impose a universal sentence count."""
    if re.search(r"szczeg[oó]ł|dokład|wyczerp|detailed|in detail|step.by.step", question, re.I):
        return "detailed: cover every requested part with explanations and useful steps"
    if re.search(r"kr[oó]tko|zwię[zź]|brief|concise|one sentence|jednym zdaniem", question, re.I):
        return "brief: give the requested facts directly, omit background and unrelated metrics"
    return "proportionate: answer directly, add only context needed to understand the facts"


def source_facts(passages, *, coherent=False):
    """Split source paragraphs into verifiable sentences or table rows, never invented claims."""
    facts = {}
    for passage_id, passage in passages.items():
        text = passage["quote"]
        rows = [line.strip() for line in text.splitlines() if line.strip()]
        code = re.fullmatch(r"```json\s*(.*?)\s*```", text.strip(), re.S)
        if code:
            try:
                value = json.loads(code[1])
                fragments = [
                    f"{key}: {item}"
                    for key, item in value.items()
                    if isinstance(item, (str, int, float, bool))
                ]
            except (ValueError, AttributeError):
                fragments = []
        elif rows and all(row.startswith("|") for row in rows):
            header = None
            fragments = []
            for row in rows:
                cells = [cell.strip() for cell in row.strip("|").split("|")]
                if all(re.fullmatch(r":?-+:?", cell) for cell in cells):
                    continue
                if header is None:
                    header = cells
                    continue
                if len(cells) == 2:
                    label = header[1] + "=" if len(header) > 1 else ""
                    fragments.append(cells[0] + ": " + label + cells[1])
                elif all(re.fullmatch(r"[-+0-9.,% ]+", value) for value in cells[1:]):
                    fragments.extend(
                        cells[0] + ": " + header[i] + "=" + value
                        for i, value in enumerate(cells[1:], 1)
                        if i < len(header)
                    )
                else:
                    fragments.append(
                        cells[0]
                        + ": "
                        + "; ".join(
                            (header[i] + "=" if i < len(header) else "") + value
                            for i, value in enumerate(cells[1:], 1)
                        )
                    )
            # A table part split at a row boundary may not include a header.
            if not any(re.search(r"\|\s*:?-+", row) for row in rows):
                fragments = [
                    " — ".join(cell.strip() for cell in row.strip("|").split("|")) for row in rows
                ]
        else:
            # A bullet is a coherent statement; wrapped continuation lines stay attached.
            if coherent and re.match(r"\s*[-*] ", text):
                fragments = [
                    " ".join(part.split())
                    for part in re.split(r"(?:^|\n)\s*[-*] ", text)
                    if part.strip()
                ]
                for fragment in fragments:
                    try:
                        plain = clean_answer(fragment)
                    except ValueError:
                        continue
                    facts[f"f{len(facts)}"] = {"passage_id": passage_id, "text": plain}
                continue
            flattened = " ".join(text.split())
            boundary = (
                r"(?<=[.!?])\s+(?=[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż])"
                if coherent
                else (r"(?<=[.!?;])\s+(?=[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż])")
            )
            fragments = re.split(boundary, flattened)
        for fragment in fragments:
            if not fragment.strip():
                continue
            try:
                plain = clean_answer(fragment)
            except ValueError:
                continue
            facts[f"f{len(facts)}"] = {"passage_id": passage_id, "text": plain}
    return facts


def render_facts(facts, question):
    """Adapt layout without adding factual content, translating facts or cutting sentences."""
    values = list(dict.fromkeys(facts))
    if response_style(question).startswith("brief"):
        return " ".join(values)
    return "\n".join("• " + value for value in values) if len(values) > 1 else values[0]


def clean_answer(value):
    """Normalize real whitespace and emphasis; never decode JSON escapes a second time."""
    if not isinstance(value, str) or not value.strip() or len(value) > 4000:
        raise ValueError("Invalid answer text")
    value = value.replace("\r\n", "\n")
    value = re.sub(r"(?m)^\s{0,3}#{1,6}\s+", "", value)
    value = re.sub(r"\*\*([^*]+)\*\*", r"\1", value)
    value = re.sub(r"`([^`\n]+)`", r"\1", value)
    value = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", value)
    if "```" in value or re.search(r"(?m)^\s*\|.*\|\s*$", value):
        raise ValueError("Answer contains a raw document or code dump")
    return re.sub(r"\n{3,}", "\n\n", value).strip()


def numeric_values(text):
    """Compare decimal commas/points and grouped counts, without rounding away differences."""
    text = re.sub(r"\[\d+\]", "", text)
    pattern = r"(?<![\w.])[-+]?(?:\d{1,3}(?:[ \u00a0]\d{3})+|\d+)(?:[.,]\d+)?(?:[eE][+-]?\d+)?"
    result = set()
    for token in re.findall(pattern, text):
        try:
            value = Decimal(token.replace(" ", "").replace("\u00a0", "").replace(",", "."))
            if value.is_finite():
                result.add(value)
        except InvalidOperation:
            pass
    return result


def validate_answer(answer, quotes):
    """Reject new numbers, fabricated identifiers and answers without exact evidence."""
    answer = clean_answer(answer)
    if re.search(
        r"(?:not (?:specified|documented|provided|available)|no information)"
        r".{0,60}(?:sources?|documentation)|"
        r"(?:nie (?:jest |są )?(?:określon|podan|udokumentowan)|brak informacji)"
        r".{0,70}(?:dokumentac|źródł)",
        answer,
        re.I | re.S,
    ):
        raise ValueError("Missing documentation is an abstention, not a sourced answer")
    if not quotes:
        raise ValueError("No evidence for answer")
    evidence = "\n".join(q["quote"] for q in quotes)
    if any(token not in evidence for token in re.findall(r"\\[nrt]", answer)):
        raise ValueError("Unexpected literal presentation escape")
    versions = re.findall(r"(?<![\w.])(?:v\d+(?:\.\d+)*|\d+(?:\.\d+){2,})(?![\w.])", answer, re.I)
    if any(
        not re.search(r"(?<![\w.])" + re.escape(v) + r"(?![\w.])", evidence, re.I) for v in versions
    ):
        raise ValueError("Answer introduced an unsupported version")
    if not numeric_values(answer) <= numeric_values(evidence):
        raise ValueError("Answer introduced an unsupported numeric value")
    for identifier in re.findall(r"\b[0-9a-fA-F]{12,64}\b", answer):
        if identifier.casefold() not in evidence.casefold():
            raise ValueError("Answer introduced an unsupported identifier")
    for marker in re.findall(r"\[\d+(?:,\s*\d+)*\]", answer):
        # A source-bound interval such as probability in [0,1] is factual data.
        # A standalone [n] remains reserved for citations added by the server.
        if "," not in marker or marker not in evidence:
            raise ValueError("Only the server can assign citation references")
    return answer


def with_sources(answer, citations, question):
    """Expose validated source paths in plain text while keeping full citations in the API."""
    explicit_polish = bool(re.search(r"po polsku|in Polish", question, re.I))
    english = not explicit_polish and bool(
        re.search(r"\bin English\b|po angielsku|^(what|why|how|describe|explain)\b", question, re.I)
    )
    prefix = "Sources" if english else "Źródła"
    paths = {}
    for i, citation in enumerate(citations, 1):
        paths.setdefault(citation["source_path"], []).append(str(i))
    sources = "; ".join(f"[{','.join(indices)}] {path}" for path, indices in paths.items())
    return f"{answer} {prefix}: {sources}."
