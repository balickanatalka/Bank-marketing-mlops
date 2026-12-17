"""Regressions for context retention, evidence budgets and source-bound citations."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from src.rag.agent import validate_quotes
from src.rag.answers import source_facts
from src.rag.context import (
    bind_citations,
    context_facts,
    coverage_gaps,
    prepare_context,
    question_aspects,
)
from src.rag.ingest import load_config
from src.rag.providers import passages_from


def chunks(text, source="docs/sensors.md"):
    return [
        {
            "chunk_id": "sensor",
            "text": text,
            "source_path": source,
            "section": "Recorded conditions",
            "document_hash": "a" * 64,
        }
    ]


def test_context_keeps_later_aspects_before_filling_with_first_topic():
    paragraphs = {
        f"p{i}": {
            "quote": f"Documented condition {i} is necessary.",
            "chunk_id": str(i),
            "source_path": "docs/sensors.md",
            "section": "Conditions",
        }
        for i in range(8)
    }

    def rank(config, passages, question):
        order = list(passages)
        if "second" in question and "first" not in question:
            order = ["p7", *order[:-1]]
        return {key: passages[key] for key in order}

    pack = prepare_context(
        {"context_passages": 4, "generation_context_characters": 2000},
        [],
        "Explain the first requirement and the second requirement.",
        make_passages=lambda context: paragraphs,
        rerank=rank,
    )
    assert "p7" in pack["passages"] and len(pack["passages"]) <= 4
    assert len(pack["passages"]) > 3


def test_fact_limit_does_not_limit_the_number_of_context_paragraphs_to_citations():
    data = chunks(
        "\n\n".join(f"Documented sensor condition {i} must be preserved." for i in range(7))
    )
    pack = prepare_context(
        {"maximum_citations": 3},
        data,
        "Explain the sensor conditions.",
        make_passages=passages_from,
        rerank=lambda config, passages, question: passages,
    )
    assert len(pack["passages"]) == 7


def test_multiple_paragraphs_share_one_exact_citation_window():
    data = chunks(
        "\n\n".join(f"The sensor condition {i} is documented and required." for i in range(5))
    )
    passages = passages_from(data)
    facts = source_facts(passages, coherent=True)
    evidence = bind_citations(list(facts), facts, passages, data)
    assert len(evidence) == 1
    assert all(f"The sensor condition {i}" in evidence[0]["quote"] for i in range(5))
    assert len(validate_quotes({"quotes": evidence}, data)) == 1


def test_unrepresentable_cross_document_evidence_refuses_instead_of_wrong_citations():
    data, passages = [], {}
    for i in range(4):
        quote = f"Document {i} contains an independently required condition."
        data.append(
            {
                "chunk_id": str(i),
                "text": quote,
                "source_path": f"docs/source{i}.md",
                "section": "Condition",
                "document_hash": str(i) * 64,
            }
        )
        passages[f"p{i}"] = {
            "chunk_id": str(i),
            "quote": quote,
            "source_path": f"docs/source{i}.md",
            "section": "Condition",
        }
    facts = source_facts(passages, coherent=True)
    with pytest.raises(ValueError, match="unchanged citation budget"):
        bind_citations(list(facts), facts, passages, data)


def test_citation_cannot_rebind_identical_text_to_a_different_source():
    quote = "The quoted condition is required for this source only."
    passages = {"p0": {"chunk_id": "sensor", "quote": quote, "source_path": "docs/original.md"}}
    facts = source_facts(passages, coherent=True)
    with pytest.raises(ValueError):
        bind_citations(list(facts), facts, passages, chunks(quote, "docs/unrelated.md"))


@pytest.mark.parametrize("budget", [True, 1, 12001])
def test_invalid_context_budget_is_rejected(budget):
    with pytest.raises(ValueError):
        prepare_context(
            {"generation_context_characters": budget},
            [],
            "A question",
            make_passages=passages_from,
            rerank=lambda *args: {},
        )


def test_decimal_comma_is_not_a_question_boundary():
    assert len(question_aspects("Wyjaśnij próg 0,5 oraz ograniczenia modelu.")) == 2


def test_explicit_anchor_omission_is_detected_without_a_model_judge():
    facts = {"f0": {"text": "AP is 0.8."}, "f1": {"text": "TV is 0.2."}}
    pack = {"facts": facts, "aspects": [{"question": "Explain AP"}, {"question": "Explain TV"}]}
    assert coverage_gaps({}, pack, "Explain AP and TV.", ["f0"])
    assert not coverage_gaps({}, pack, "Explain AP and TV.", ["f0", "f1"])


def test_acronym_can_be_supported_by_its_full_spelling():
    pack = {
        "facts": {
            "f0": {"text": "Average Precision is 0.8.", "passage_id": "p0"},
            "f1": {"text": "AP is the ranking metric.", "passage_id": "p1"},
        },
        "aspects": [{"question": "Give AP", "paragraphs": ["p0"]}],
    }
    assert not coverage_gaps({}, pack, "Give AP.", ["f0"])


def test_nested_json_retains_paths_and_decimal_precision():
    fence = chr(96) * 3
    quote = fence + 'json\n{"split":{"train":0.600,"validation":0.150}}\n' + fence
    facts = context_facts({"p0": {"quote": quote}})
    assert {f["text"] for f in facts.values()} == {"split.train: 0.600", "split.validation: 0.150"}


@pytest.mark.parametrize("omit_second", [False, True])
def test_generator_retains_facts_and_checks_coverage_before_self_verification(
    monkeypatch, omit_second
):
    import agent_framework
    import agent_framework_ollama

    from src.rag import providers

    calls = []

    class Client:
        def __init__(self, **kwargs):
            pass

        async def close(self):
            pass

    class Agent:
        def __init__(self, **kwargs):
            assert kwargs["tools"] == []

        async def run(self, payload, **kwargs):
            request = json.loads(payload)
            calls.append(request)
            result = (
                {"supported": True, "complete": True}
                if "answer" in request
                else {"supported": True, "facts": ["e0"] if omit_second else ["e0", "e1"]}
            )
            return SimpleNamespace(text=json.dumps(result), usage_details={})

    monkeypatch.setattr(agent_framework, "Agent", Agent)
    monkeypatch.setattr(agent_framework_ollama, "OllamaChatClient", Client)
    monkeypatch.setattr(providers, "verify_models", lambda *args: None)
    monkeypatch.setattr(providers, "rank_passages", lambda config, passages, question: passages)
    config = load_config() | {"context_policy": "balanced_v1"}
    result, metadata = asyncio.run(
        providers.generate_answer(
            config,
            {"verification": "choose", "answer_verification": "check"},
            chunks("The recorded AP is 0.8.\n\nThe recorded TV is 0.2."),
            "Explain AP and TV.",
        )
    )
    assert bool(result["quotes"]) is not omit_second
    assert len(calls) == (1 if omit_second else 2)
    if not omit_second:
        assert "0.8" in result["answer"] and "0.2" in result["answer"]
        assert len(result["quotes"]) == 1
    assert metadata["context_policy"] == "balanced_v1"


def test_legacy_and_balanced_policy_are_separate(monkeypatch):
    from src.rag import providers

    with pytest.raises(ValueError, match="context policy"):
        asyncio.run(providers.generate_answer({"context_policy": "typo"}, {}, [], "Question"))


def test_retrieval_reserves_later_aspects_before_expanding_the_first_topic():
    from src.rag.retrieval_context import retrieve_balanced

    def search(query):
        prefix = "later" if "second" in query and "first" not in query else "first"
        return "version", [{"chunk_id": f"{prefix}{i}", "text": "x" * 600} for i in range(5)]

    _, selected = retrieve_balanced(
        {"context_characters": 1200}, "Explain the first topic and the second topic.", search
    )
    assert {c["chunk_id"] for c in selected} == {"first0", "later0"}


def test_retrieval_rejects_mixed_index_versions():
    from src.rag.retrieval_context import retrieve_balanced

    versions = iter(["old", "new", "new"])
    with pytest.raises(ValueError, match="Sources changed"):
        retrieve_balanced(
            {"context_characters": 1200},
            "Explain first and second topics.",
            lambda query: (next(versions), []),
        )


@pytest.mark.parametrize("word", ["Zaznacz", "Wyjaśnij", "Przedstaw"])
def test_polish_request_verbs_are_not_unknown_named_entities(word):
    from src.rag.agent import references_supported

    assert references_supported(
        word + " model score.", [{"text": "The model score is documented."}]
    )


def test_sentence_citation_keeps_qualification_and_avoids_unrelated_parent_text():
    from src.rag.context import support_quote

    fact = "The score is 0.8; it is not a calibrated probability."
    paragraph = (
        "An unrelated introduction explains the sensor. " + fact + " A later note is unrelated."
    )
    assert support_quote(fact, paragraph) == fact


def test_numeric_overlap_cannot_replace_substantive_subject_support(monkeypatch):
    import agent_framework
    import agent_framework_ollama

    from src.rag import contextual, providers

    calls = []

    class Client:
        def __init__(self, **kwargs):
            pass

        async def close(self):
            pass

    async def stage(agent, payload, *args):
        calls.append(payload)
        return SimpleNamespace(
            text=json.dumps({"supported": True, "facts": ["e0"]}), usage_details={}
        )

    monkeypatch.setattr(agent_framework, "Agent", lambda **kwargs: None)
    monkeypatch.setattr(agent_framework_ollama, "OllamaChatClient", Client)
    monkeypatch.setattr(contextual, "run_stage", stage)
    monkeypatch.setattr(providers, "verify_models", lambda *args: None)
    monkeypatch.setattr(providers, "rank_passages", lambda config, passages, question: passages)
    result, metadata = asyncio.run(
        providers.generate_answer(
            load_config() | {"context_policy": "balanced_v1"},
            {"verification": "choose", "answer_verification": "check"},
            chunks("The report publication year is 2042."),
            "What was warehouse throughput in 2042?",
        )
    )
    assert not result["quotes"] and len(calls) == 1
    assert metadata["abstention_stage"] == "answer_validation"


def test_balanced_retrieval_does_not_bypass_the_incomplete_index_guard(monkeypatch):
    import qdrant_client

    from src.rag import retrieval

    class Client:
        def __init__(self, **kwargs):
            pass

        def count(self, *args, **kwargs):
            return SimpleNamespace(count=1)

        def close(self):
            pass

    monkeypatch.setattr(qdrant_client, "QdrantClient", Client)
    monkeypatch.setattr(
        retrieval, "snapshot", lambda *args: ("version", [{"chunk_id": "one"}, {"chunk_id": "two"}])
    )
    monkeypatch.setattr(retrieval, "embed", lambda *args: pytest.fail("Incomplete index"))
    with pytest.raises(ValueError, match="Incomplete"):
        retrieval.retrieve(
            load_config() | {"answer_policy": "evidence_v2", "context_policy": "balanced_v1"},
            "Explain the first and second conditions.",
        )
