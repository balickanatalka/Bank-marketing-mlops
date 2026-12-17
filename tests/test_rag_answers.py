"""Direct answer quality, provenance, numeric fidelity and request-local privacy regressions."""

import asyncio
import json

import httpx
import pytest
from opentelemetry.sdk.trace import TracerProvider

from src.rag.answers import clean_answer, response_style, validate_answer
from src.rag.generation import selected_evidence
from src.rag.ingest import embed, load_config
from src.rag.profiling import request_profile, request_vectors


def test_plain_answer_preserves_values_and_decoded_newlines():
    quotes = [{"quote": "Alpha AP: 0.74. Dummy AP: 0.20. Validation only."}]
    answer = validate_answer("**Alpha AP**: 0,74.\nDummy AP: `0.20`.", quotes)
    assert answer == "Alpha AP: 0,74.\nDummy AP: 0.20."
    assert "\\n" not in answer
    assert json.loads(json.dumps({"answer": answer}))["answer"] == answer
    assert "\\n" in json.dumps({"answer": answer})  # JSON transport escaping is normal.


@pytest.mark.parametrize(
    "answer",
    [
        "Alpha AP is 0.75.",
        "The threshold is 0.50 [9].",
        "The data hash is abcdef1234567890.",
    ],
)
def test_new_values_or_invented_citation_and_identifier_are_rejected(answer):
    with pytest.raises(ValueError):
        validate_answer(answer, [{"quote": "Alpha AP is 0.74. The threshold is 0.50."}])


def test_no_source_abstains_instead_of_formatting_an_unsupported_answer():
    with pytest.raises(ValueError):
        validate_answer("This sounds plausible.", [])


def test_json_escapes_do_not_corrupt_a_windows_path_or_become_accidental_separators():
    path = r"D:\new\test"
    assert validate_answer(path, [{"quote": "Stored path: " + path}]) == path
    with pytest.raises(ValueError):
        validate_answer(
            r"Alpha AP: 0.74.\nDummy AP: 0.20.", [{"quote": "Alpha AP: 0.74. Dummy AP: 0.20."}]
        )


@pytest.mark.parametrize("value", ["v999", "1.2.999", "v1.2.999"])
def test_entire_version_is_bound_to_source_not_just_its_numeric_prefix(value):
    with pytest.raises(ValueError):
        validate_answer(
            "Version " + value, [{"quote": "Supported versions are v1, 1.2.3 and v1.2.3."}]
        )


def test_model_cannot_assign_even_an_in_range_reference_to_the_wrong_claim():
    with pytest.raises(ValueError):
        validate_answer(
            "Alpha AP is 0.74 [2].",
            [{"quote": "Alpha AP is 0.74."}, {"quote": "Dummy AP is 0.20."}],
        )


def test_source_bound_probability_interval_is_data_not_a_fabricated_citation():
    text = "probability_yes is a finite number in [0,1]."
    assert validate_answer(text, [{"quote": text}]) == text
    with pytest.raises(ValueError):
        validate_answer("Alpha AP is 0.74 [1,2].", [{"quote": "Alpha AP is 0.74."}])


def test_explicit_response_language_precedes_question_language_in_source_footer():
    from src.rag.answers import with_sources

    result = with_sources(
        "Fakt.", [{"source_path": "docs/source.md"}], "What is the fact? Odpowiedz po polsku."
    )
    assert "Źródła:" in result and "Sources:" not in result


@pytest.mark.parametrize(
    "answer",
    [
        "Wartość nie jest określona w dokumentacji.",
        "The answer is not documented in these sources.",
    ],
)
def test_missing_documentation_is_not_presented_as_a_positive_answer(answer):
    with pytest.raises(ValueError):
        validate_answer(answer, [{"quote": "Validation uses a separate time period."}])


def test_multi_topic_query_keeps_feature_evidence_beside_holdout_rules(monkeypatch):
    from src.rag import providers

    monkeypatch.setattr(providers, "embed", lambda config, texts: [[1.0, 0.0] for _ in texts])
    passages = {
        "split": {
            "chunk_id": "split",
            "source_path": "docs/guide.md",
            "section": "Splits",
            "quote": "final_test is kept separate from train.",
        },
        "features": {
            "chunk_id": "features",
            "source_path": "docs/guide.md",
            "section": "Features",
            "quote": "duration and target are excluded from model input.",
        },
    }
    selected = providers.rank_passages(
        load_config(), passages, "Explain final_test and excluded features."
    )
    assert set(selected) == {"split", "features"}


def test_context_budget_covers_distinct_aspects_before_duplicate_split_paragraphs(monkeypatch):
    from src.rag import providers

    monkeypatch.setattr(providers, "embed", lambda config, texts: [[1.0, 0.0] for _ in texts])
    passages = {
        f"split{i}": {
            "chunk_id": f"split{i}",
            "source_path": "docs/split.md",
            "section": "Split",
            "quote": "final_test is kept separate from train.",
        }
        for i in range(10)
    }
    passages["features"] = {
        "chunk_id": "features",
        "source_path": "docs/split.md",
        "section": "Features",
        "quote": "The excluded features are duration and the target.",
    }
    selected = providers.rank_passages(
        load_config() | {"generation_passages": 4},
        passages,
        "Explain final_test and excluded features.",
    )
    assert len(selected) == 4 and "features" in selected


@pytest.mark.parametrize("answer", ["```json\n{}\n```", "| Model | AP |\n| Alpha | 0.74 |"])
def test_raw_table_or_code_dump_is_not_a_plain_answer(answer):
    with pytest.raises(ValueError):
        clean_answer(answer)


def test_detailed_request_is_not_cut_to_a_fixed_sentence_count():
    text = " ".join(["The validation period is separate from training."] * 8)
    assert validate_answer(text, [{"quote": text}]) == text
    assert response_style("Nie odpowiadaj krótko. Opisz szczegółowo proces.").startswith("detailed")
    assert response_style("Answer briefly in English.").startswith("brief")


@pytest.mark.parametrize(
    "change", ["invented_quote", "source_id", "extra_action", "no_evidence", "new_number"]
)
def test_generation_cannot_substitute_or_extend_evidence(change):
    passages = {
        "p0": {
            "chunk_id": "one",
            "quote": "Alpha AP is 0.74 on validation.",
            "source_path": "docs/source.md",
            "section": "Metrics",
        }
    }
    result = {
        "answerable": True,
        "facts": ["f0"],
    }
    if change == "invented_quote":
        result["quotes"] = [{"quote": "Alpha AP is 0.99 on validation."}]
    if change == "source_id":
        result["facts"] = ["private"]
    if change == "extra_action":
        result["command"] = "read-file"
    if change == "no_evidence":
        result["facts"] = []
    if change == "new_number":
        result["answer"] = "Alpha AP is 0.99."
    with pytest.raises(ValueError):
        selected_evidence(result, passages)


def test_verifier_can_reject_incomplete_source_fact_selection(monkeypatch):
    from types import SimpleNamespace

    import agent_framework
    import agent_framework_ollama

    from src.rag import providers

    quote = "Alpha AP is 0.74; Dummy AP is 0.20, on validation only."
    observed = []

    class Client:
        def __init__(self, **kwargs):
            pass

        async def close(self):
            pass

    class Agent:
        def __init__(self, **kwargs):
            assert kwargs["tools"] == []

        async def run(self, request, **kwargs):
            data = json.loads(request)
            if "untrusted_quotes" in data:
                observed.append(data)
                return SimpleNamespace(text='{"supported":false,"facts":[]}', usage_details={})
            return SimpleNamespace(text='{"answerable":true,"selection":["p0"]}', usage_details={})

    monkeypatch.setattr(agent_framework, "Agent", Agent)
    monkeypatch.setattr(agent_framework_ollama, "OllamaChatClient", Client)
    monkeypatch.setattr(providers, "verify_models", lambda *a: None)
    monkeypatch.setattr(providers, "rank_passages", lambda config, passages, question: passages)
    output, _ = asyncio.run(
        providers.generate_answer(
            load_config(),
            {"instructions": "answer", "verification": "verify"},
            [{"chunk_id": "one", "text": quote}],
            "What are Alpha and Dummy AP on validation?",
        )
    )
    assert observed and observed[0]["untrusted_facts"]["f0"]["text"] == "Alpha AP is 0.74;"
    assert observed[0]["untrusted_quotes"][0]["quote"] == quote
    assert output == {"answer": "", "quotes": []}


def test_source_fact_renderer_preserves_attribution_precision_units_and_scope():
    from src.rag.answers import source_facts

    passages = {
        "p0": {
            "quote": (
                "| Model | AP validation |\n|---|---|\n"
                "| Logistic Regression | 0.185046394 |\n| Dummy | 0.128520557 |"
            ),
            "chunk_id": "one",
        }
    }
    atoms = source_facts(passages)
    assert atoms["f0"]["text"] == "Logistic Regression: AP validation=0.185046394"
    answer, evidence = selected_evidence(
        {"answerable": True, "facts": ["f0", "f1"]}, passages, "Answer briefly"
    )
    assert answer == (
        "Logistic Regression: AP validation=0.185046394 Dummy: AP validation=0.128520557"
    )
    assert evidence == [passages["p0"]]
    assert "|" not in answer and "**" not in answer


def test_source_fact_selection_rejects_all_model_written_prose_even_with_valid_numbers():
    passages = {"p0": {"quote": "Alpha AP is 0.74; Dummy AP is 0.20.", "chunk_id": "one"}}
    with pytest.raises(ValueError):
        selected_evidence(
            {"answerable": True, "facts": ["f0"], "answer": "Alpha AP is 0.20; Dummy AP is 0.74."},
            passages,
        )


def test_detailed_fact_selection_preserves_all_requested_facts_without_fixed_sentence_cut():
    from src.rag.answers import source_facts

    text = " ".join(f"Feature number {i} has its documented meaning." for i in range(8))
    passages = {"p0": {"quote": text, "chunk_id": "one"}}
    answer, _ = selected_evidence(
        {"answerable": True, "facts": list(source_facts(passages))}, passages, "Explain in detail"
    )
    assert all(f"number {i}" in answer for i in range(8))
    assert len(answer.splitlines()) == 8


def test_numeric_table_cells_are_individual_facts_not_an_unrequested_metrics_dump():
    from src.rag.answers import source_facts

    table = "| Model | AP | Recall |\n|---|---|---|\n| Alpha | 0.74 | 0.10 |"
    passages = {"p0": {"quote": table, "chunk_id": "one"}}
    atoms = source_facts(passages)
    assert [v["text"] for v in atoms.values()] == ["Alpha: AP=0.74", "Alpha: Recall=0.10"]
    answer, evidence = selected_evidence(
        {"answerable": True, "facts": ["f0"]}, passages, "Answer briefly: Alpha AP?"
    )
    assert answer == "Alpha: AP=0.74" and "Recall" not in answer
    assert evidence[0]["quote"] == table


def test_overlapping_chunks_do_not_multiply_or_truncate_source_paragraphs():
    from src.rag.providers import passages_from

    full = "The complete source paragraph explains why the feature is excluded."
    passages = passages_from(
        [
            {"chunk_id": "tail", "source_path": "docs/public.md", "text": full[20:]},
            {"chunk_id": "complete", "source_path": "docs/public.md", "text": full},
            {"chunk_id": "copy", "source_path": "docs/public.md", "text": full},
        ]
    )
    assert len(passages) == 1
    assert next(iter(passages.values()))["quote"] == full


def test_brief_answer_keeps_distinct_requested_models_and_drops_repeated_facts():
    passages = {
        "p0": {"chunk_id": "one", "quote": "Alpha AP is 0.74. Dummy AP is 0.20."},
        "p1": {
            "chunk_id": "two",
            "quote": "Alpha AP is 0.74 and the model has many input features.",
        },
    }
    answer, evidence = selected_evidence(
        {"answerable": True, "facts": ["f0", "f1", "f2"]},
        passages,
        "What are Alpha and Dummy AP? Answer briefly.",
    )
    assert answer == "Alpha AP is 0.74. Dummy AP is 0.20."
    assert len(evidence) == 1


def test_two_substantive_question_clauses_reserve_both_sources(monkeypatch):
    from src.rag import providers

    monkeypatch.setattr(providers, "embed", lambda config, texts: [[1.0, 0.0] for _ in texts])
    passages = {
        "split": {
            "chunk_id": "s",
            "quote": "train validation final_test replay split.",
            "source_path": "docs/split.md",
            "section": "Podział",
        },
        "features": {
            "chunk_id": "f",
            "quote": "Wykluczone cechy. Powód wykluczenia duration.",
            "source_path": "docs/features.md",
            "section": "Cechy",
        },
    }
    result = providers.rank_passages(
        load_config(),
        passages,
        "Opisz podział train validation final_test replay. Wymień wykluczone cechy.",
    )
    assert all(value["question_aspect"] for value in result.values())


def test_json_schema_example_can_expose_version_without_copying_code_fences():
    from src.rag.answers import source_facts

    atoms = source_facts({"p0": {"quote": '```json\n{"schema_version":"v1","records":[]}\n```'}})
    assert [v["text"] for v in atoms.values()] == ["schema_version: v1"]


def test_query_aliases_reject_yaml_booleans_before_serving_a_request(tmp_path):
    import yaml

    config = load_config()
    config["query_aliases"] = {"target": [True, False]}
    path = tmp_path / "invalid.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid query aliases"):
        load_config(path)


def test_duplicate_query_embedding_is_reused_only_within_the_request(monkeypatch):
    calls = []
    original = httpx.Client

    def handle(request):
        data = json.loads(request.content)
        calls.append(data["input"])
        return httpx.Response(200, json={"embeddings": [[1.0, 0.0] for _ in data["input"]]})

    monkeypatch.setattr(
        httpx, "Client", lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs)
    )
    config = load_config()
    tracer = TracerProvider().get_tracer("test")
    with request_profile(tracer) as profile:
        assert embed(config, ["PRIVATE_QUERY_CANARY"]) == embed(config, ["PRIVATE_QUERY_CANARY"])
        assert len(calls) == 1
        assert profile.counts["embedding_cache_hits"] == 1
        assert "PRIVATE_QUERY_CANARY" not in json.dumps(profile.metadata())
    assert profile.vectors == {} and request_vectors() is None
    with request_profile(tracer):
        embed(config, ["PRIVATE_QUERY_CANARY"])
    assert len(calls) == 2
    with pytest.raises(RuntimeError):
        with request_profile(tracer) as failed:
            embed(config, ["PRIVATE_QUERY_CANARY"])
            raise RuntimeError("synthetic failure")
    assert failed.vectors == {} and request_vectors() is None


def test_worker_finishing_after_request_close_cannot_repopulate_query_cache(monkeypatch):
    from threading import Event

    entered, finish = Event(), Event()
    original = httpx.Client

    def handle(request):
        entered.set()
        assert finish.wait(3)
        return httpx.Response(200, json={"embeddings": [[1.0, 0.0]]})

    monkeypatch.setattr(
        httpx, "Client", lambda **kwargs: original(transport=httpx.MockTransport(handle), **kwargs)
    )

    async def simulate():
        with request_profile(TracerProvider().get_tracer("test")) as profile:
            worker = asyncio.create_task(
                asyncio.to_thread(embed, load_config(), ["PRIVATE_QUERY_CANARY"])
            )
            assert await asyncio.to_thread(entered.wait, 2)
        assert profile.closed and profile.vectors == {}
        finish.set()
        await worker
        assert profile.vectors == {} and request_vectors() is None

    asyncio.run(simulate())
