"""Independent synthetic regressions for lexical coverage and exact source windows."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from src.rag.agent import validate_quotes
from src.rag.context import bind_citations, coverage_gaps


def evidence(text, *, source="docs/turbine.md", section="Telemetry", identity="turbine"):
    return {
        "chunk_id": identity,
        "text": text,
        "source_path": source,
        "section": section,
        "document_hash": "a" * 64,
    }


def fact_pack(first, second):
    facts = {
        "f0": {"text": first, "passage_id": "p0"},
        "f1": {"text": second, "passage_id": "p1"},
    }
    passages = {
        key: {"quote": text, "source_path": "docs/turbine.md", "section": "Telemetry"}
        for key, text in [("p0", first), ("p1", second)]
    }
    return facts, passages


def test_coverage_accepts_direct_topic_support_outside_ranked_paragraphs():
    pack = {
        "facts": {
            "log": {"text": "Record retention lasts twelve years.", "passage_id": "p0"},
            "reading": {"text": "Pressure is 12.750 kPa.", "passage_id": "p1"},
        },
        "aspects": [{"question": "Record the pressure", "paragraphs": ["p0"]}],
    }
    assert not coverage_gaps({}, pack, "Record the pressure", ["reading"])


def test_coverage_does_not_replace_a_missing_topic_with_a_shared_year():
    pack = {
        "facts": {
            "pressure": {"text": "Pressure is documented.", "passage_id": "p0"},
            "year": {"text": "The report was published in 2047.", "passage_id": "p1"},
        },
        "aspects": [{"question": "Pressure in 2047", "paragraphs": ["p0"]}],
    }
    assert coverage_gaps({}, pack, "Pressure in 2047", ["year"])


@pytest.mark.parametrize("selected,missing", [(["f0"], True), (["f0", "f1"], False)])
def test_each_explicit_sensor_topic_remains_required(selected, missing):
    facts, _ = fact_pack("Pressure is 12.750 kPa.", "Temperature is 301.25 K.")
    pack = {
        "facts": facts,
        "aspects": [{"question": "Pressure"}, {"question": "Temperature"}],
    }
    assert bool(coverage_gaps({}, pack, "Pressure and temperature", selected)) is missing


@pytest.mark.parametrize("filler_length", [1250, 1550])
def test_citation_uses_a_later_exact_occurrence_when_first_window_is_too_wide(filler_length):
    first = "The turbine pressure is 12.750 kPa."
    second = "The turbine temperature is 301.25 K."
    facts, passages = fact_pack(first, second)
    chunk = evidence(first + " " + "x" * filler_length + " " + first + " " + second)
    quotes = bind_citations(list(facts), facts, passages, [chunk], maximum=1)
    assert len(quotes) == 1 and quotes[0]["quote"] == first + " " + second
    assert len(validate_quotes({"quotes": quotes}, [chunk])) == 1


def test_repeated_occurrences_cannot_set_the_bit_of_a_missing_fact():
    first = "The turbine pressure is 12.750 kPa."
    second = "The turbine temperature is 301.25 K."
    facts, passages = fact_pack(first, second)
    # Three occurrences of fact 0 must never become binary 11 (facts 0 and 1).
    with pytest.raises(ValueError, match="citation budget"):
        bind_citations(list(facts), facts, passages, [evidence(" ".join([first] * 3))])


@pytest.mark.parametrize("mismatch", ["source_path", "section"])
def test_later_occurrences_do_not_authorize_another_source_or_section(mismatch):
    first = "The turbine pressure is 12.750 kPa."
    second = "The turbine temperature is 301.25 K."
    facts, passages = fact_pack(first, second)
    chunk = evidence(first + " " + second)
    chunk[mismatch] = "unrelated"
    with pytest.raises(ValueError, match="citation budget"):
        bind_citations(list(facts), facts, passages, [chunk])


@pytest.mark.parametrize("maximum", [True, 0, 4])
def test_invalid_citation_budget_fails_closed(maximum):
    facts, passages = fact_pack("Pressure is 12.750 kPa.", "Temperature is 301.25 K.")
    with pytest.raises(ValueError, match="Invalid citation budget"):
        bind_citations(list(facts), facts, passages, [], maximum=maximum)


@pytest.mark.parametrize("maximum", [1, 2])
def test_contextual_generator_honors_the_configured_citation_limit(monkeypatch, maximum):
    import agent_framework
    import agent_framework_ollama

    from src.rag import contextual, providers
    from src.rag.ingest import load_config

    calls = []

    class Client:
        def __init__(self, **kwargs):
            pass

        async def close(self):
            pass

    async def stage(agent, payload, *args):
        calls.append(payload)
        choice = (
            {"supported": True, "complete": True}
            if "answer" in payload
            else {"supported": True, "facts": list(payload["untrusted_facts"])}
        )
        return SimpleNamespace(text=json.dumps(choice), usage_details={})

    monkeypatch.setattr(agent_framework, "Agent", lambda **kwargs: None)
    monkeypatch.setattr(agent_framework_ollama, "OllamaChatClient", Client)
    monkeypatch.setattr(contextual, "run_stage", stage)
    monkeypatch.setattr(providers, "verify_models", lambda *args: None)
    monkeypatch.setattr(providers, "rank_passages", lambda config, passages, question: passages)
    chunks = [
        evidence("Pressure is 12.750 kPa."),
        evidence("Temperature is 301.25 K.", source="docs/thermal.md", identity="thermal"),
    ]
    reply, metadata = asyncio.run(
        providers.generate_answer(
            load_config() | {"context_policy": "balanced_v1", "maximum_citations": maximum},
            {"verification": "Select facts", "answer_verification": "Verify answer"},
            chunks,
            "Pressure and temperature",
        )
    )
    if maximum == 1:
        assert reply["quotes"] == []
        assert metadata["abstention_stage"] == "citation_binding"
        assert len(calls) == 1
    else:
        assert len(validate_quotes({"quotes": reply["quotes"]}, chunks)) == 2
        assert metadata["abstention_stage"] is None
        assert "12.750" in reply["answer"] and "301.25" in reply["answer"]
        assert len(calls) == 2
