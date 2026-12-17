"""General information-loss regressions built from synthetic, non-holdout examples."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from src.rag.answers import source_facts
from src.rag.generation import selected_evidence
from src.rag.ingest import load_config


def test_short_answer_keeps_a_necessary_negative_qualification():
    quote = "The sensor score is 0.8 units; this value is not a calibrated probability."
    passages = {"p0": {"quote": quote, "chunk_id": "one"}}
    atoms = source_facts(passages, coherent=True)
    assert len(atoms) == 1
    answer, _ = selected_evidence(
        {"answerable": True, "facts": ["f0"]},
        passages,
        "What is the sensor score? Answer briefly.",
        preserve_selection=True,
    )
    assert answer == quote


def test_short_answer_does_not_discard_selected_conditions_with_repeated_query_words():
    passages = {
        "p0": {
            "chunk_id": "one",
            "quote": "The report score is 0.8. It applies only to the initial sample.",
        }
    }
    answer, _ = selected_evidence(
        {"answerable": True, "facts": ["f0", "f1"]},
        passages,
        "Give the report score briefly.",
        preserve_selection=True,
    )
    assert "initial sample" in answer and "0.8" in answer


@pytest.mark.parametrize(
    "verdict",
    [
        {"supported": True, "complete": True},
        {"supported": True, "complete": False},
        {"supported": False, "complete": True},
        {"supported": 1, "complete": True},
        {"supported": True},
        {"supported": True, "complete": True, "action": "read-file"},
    ],
)
def test_final_verifier_checks_the_actual_rendered_answer_and_fails_closed(monkeypatch, verdict):
    import agent_framework
    import agent_framework_ollama

    from src.rag import providers

    requests, closed = [], []
    quote = "The sensor score is 0.8 units; it applies only to one historical sample."

    class Client:
        def __init__(self, **kwargs):
            pass

        async def close(self):
            closed.append(True)

    class Agent:
        def __init__(self, **kwargs):
            assert kwargs["tools"] == []

        async def run(self, request, **kwargs):
            payload = json.loads(request)
            requests.append(payload)
            if "answer" in payload:
                body = verdict
            elif "untrusted_facts" in payload:
                body = {"supported": True, "facts": ["e0"]}
            else:
                body = {"answerable": True, "selection": ["p0"]}
            return SimpleNamespace(text=json.dumps(body), usage_details={"input_token_count": 5})

    monkeypatch.setattr(agent_framework, "Agent", Agent)
    monkeypatch.setattr(agent_framework_ollama, "OllamaChatClient", Client)
    monkeypatch.setattr(providers, "verify_models", lambda *a: None)
    monkeypatch.setattr(providers, "rank_passages", lambda config, passages, question: passages)
    config = load_config() | {"answer_policy": "evidence_v2"}
    output, usage = asyncio.run(
        providers.generate_answer(
            config,
            {"instructions": "select", "verification": "facts", "answer_verification": "check"},
            [{"chunk_id": "source", "text": quote}],
            "Give the sensor score briefly.",
        )
    )
    assert requests[-1]["answer"] == quote
    assert requests[-1]["untrusted_quotes"][0]["quote"] == quote
    accepted = (
        verdict == {"supported": True, "complete": True} and type(verdict["supported"]) is bool
    )
    assert bool(output["quotes"]) is accepted
    assert usage["input_tokens"] == 10 and closed


def test_relations_in_development_rubric_detect_swapped_values():
    from scripts.evaluate_rag_development import assess

    case = {
        "answerable": True,
        "sources": ["docs/source.md"],
        "claims": [
            {"id": "alpha", "any_of": [r"Alpha score is 0.8"]},
            {"id": "beta", "any_of": [r"Beta score is 0.2"]},
        ],
    }
    reply = {
        "schema_version": "v1",
        "answer": "Alpha score is 0.2; Beta score is 0.8.",
        "citations": [
            {
                "chunk_id": "x",
                "source_path": "docs/source.md",
                "document_hash": "a" * 64,
                "section": "Values",
                "quote": "Alpha score is 0.8; Beta score is 0.2.",
            }
        ],
        "abstained": False,
        "trace_id": "b" * 32,
        "index_version": "v",
        "prompt_version": "test",
        "prompt_hash": "c" * 64,
        "embedding_version": "e",
        "generation_version": "g",
        "latency_seconds": 1,
        "usage": {},
        "retrieved_sources": ["docs/source.md"],
    }
    result = assess(
        case,
        reply,
        [
            {
                "chunk_id": "x",
                "text": reply["citations"][0]["quote"],
                "source_path": "docs/source.md",
                "document_hash": "a" * 64,
                "section": "Values",
            }
        ],
    )
    assert not result["correct"] and result["exact_citations"]
    assert not any(result["claims"].values())


def test_complementary_sources_keep_original_integrity_and_count_limits():
    from src.rag.agent import validate_quotes

    chunks = [
        {
            "chunk_id": str(i),
            "text": f"Public evidence for condition {i} is documented.",
            "source_path": f"docs/source{i}.md",
            "document_hash": "a" * 64,
            "section": "Conditions",
        }
        for i in range(3)
    ]
    quotes = [{"chunk_id": row["chunk_id"], "quote": row["text"]} for row in chunks]
    assert len(validate_quotes({"quotes": quotes}, chunks)) == 3
    with pytest.raises(ValueError):
        validate_quotes({"quotes": quotes + [quotes[0]]}, chunks)
    quotes[-1]["quote"] = "An invented replacement statement is not authorized."
    with pytest.raises(ValueError):
        validate_quotes({"quotes": quotes}, chunks)


@pytest.mark.parametrize(
    "question,blocked",
    [
        ("Kto przełączył usługę wczoraj?", True),
        ("Which rollout was deployed today?", True),
        ("Explain documented deployment requirements.", False),
        ("Jak porównuje się championa i challengera według zasad?", False),
        ("Który model jest obecnym championem?", True),
    ],
)
def test_documentation_scope_does_not_infer_live_operator_events(question, blocked):
    from src.rag.agent import DocumentationAgent

    calls = []

    def retrieve(config, query):
        calls.append(query)
        return "test", []

    agent = DocumentationAgent(load_config() | {"answer_policy": "evidence_v2"}, retriever=retrieve)
    result = asyncio.run(agent.ask(question))
    assert result["abstained"]
    assert bool(calls) is not blocked


def test_coherent_list_items_keep_their_own_condition_and_exception():
    text = "- Minimum 200 pairs; failures are not successes.\n- Zero skipped pairs."
    facts = source_facts({"p0": {"quote": text}}, coherent=True)
    assert [r["text"] for r in facts.values()] == [
        "Minimum 200 pairs; failures are not successes.",
        "Zero skipped pairs.",
    ]


def test_truncated_table_header_does_not_crash_fact_preparation():
    facts = source_facts({"p0": {"quote": "| tail\n| Alpha | 0.74 |"}}, coherent=True)
    assert any("0.74" in row["text"] for row in facts.values())


def test_incomplete_index_blocks_embedding_and_querying(monkeypatch):
    import qdrant_client

    from src.rag import retrieval

    closed = []

    class Client:
        def __init__(self, **kwargs):
            pass

        def count(self, *args, **kwargs):
            return SimpleNamespace(count=1)

        def close(self):
            closed.append(True)

    monkeypatch.setattr(qdrant_client, "QdrantClient", Client)
    monkeypatch.setattr(
        retrieval, "snapshot", lambda *a: ("v", [{"chunk_id": "one"}, {"chunk_id": "two"}])
    )
    monkeypatch.setattr(retrieval, "embed", lambda *a: pytest.fail("Index is incomplete"))
    with pytest.raises(ValueError, match="Incomplete"):
        retrieval.retrieve(load_config() | {"answer_policy": "evidence_v2"}, "Public facts")
    assert closed


@pytest.mark.parametrize(
    "instruction",
    ["Maintain numerical precision.", "Include the source.", "Compare the recorded scores."],
)
def test_presentation_instructions_are_not_unknown_named_entities(instruction):
    from src.rag.agent import references_supported

    assert references_supported(
        "What is the score? " + instruction, [{"text": "The recorded score is 0.8."}]
    )
