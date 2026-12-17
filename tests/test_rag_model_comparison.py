"""Guard experimental evidence isolation and prevent optimistic component scoring."""

import json

import pytest

from scripts.compare_rag_models import (
    ARMS,
    SET,
    assert_installed,
    assess,
    decode_selection,
    model_payload,
    selection_schema,
    write_new,
)
from src.rag.answers import source_facts


def test_public_development_cases_are_valid_and_have_independent_claim_rubrics():
    cases = [json.loads(line) for line in SET.read_text(encoding="utf-8").splitlines()]
    assert len({case["id"] for case in cases}) == 16
    assert {case["language"] for case in cases} == {"pl", "en"}
    assert all(
        case.get("claims") and case.get("source_groups") for case in cases if case["answerable"]
    )


def fixture():
    quote = "The documented sensor score is 0.8; it is not a calibrated probability."
    passages = {
        "p0": {
            "quote": quote,
            "chunk_id": "one",
            "source_path": "docs/source.md",
            "section": "Scope",
        }
    }
    return {
        "case": {
            "question": "Give the sensor score briefly.",
            "language": "en",
            "claims": [{"id": "score", "any_of": ["0.8"]}],
        },
        "passages": passages,
        "arms": {arm: source_facts(passages, coherent=True) for arm in ARMS},
        "chunks": [
            {
                "chunk_id": "one",
                "text": quote,
                "source_path": "docs/source.md",
                "section": "Scope",
                "document_hash": "a" * 64,
            }
        ],
    }


def test_model_input_does_not_contain_expected_answers_or_rubrics():
    payload = model_payload(fixture(), ARMS[0], {"maximum_citations": 3})
    assert "claims" not in json.dumps(payload)
    assert "source_groups" not in payload and "answerable" not in payload
    assert payload["maximum_evidence_paragraphs"] == 3


def test_selected_source_fact_retains_its_qualification_and_exact_provenance():
    data = fixture()
    reply = decode_selection('{"supported":true,"facts":["f0"]}', data, ARMS[0])
    assert "not a calibrated probability" in reply["answer"]
    assert reply["citations"][0]["document_hash"] == "a" * 64


@pytest.mark.parametrize(
    "content",
    [
        '{"supported":1,"facts":[]}',
        '{"supported":false,"facts":["f0"]}',
        '{"supported":true,"facts":["unknown"]}',
        '{"supported":true,"facts":[]}',
        '{"supported":true,"facts":["f0"],"action":"read_file"}',
    ],
)
def test_invalid_or_injected_selections_fail_closed(content):
    with pytest.raises(ValueError):
        decode_selection(content, fixture(), ARMS[0])


def test_incomplete_answer_fails_even_with_a_valid_quote_and_primary_source():
    case = {
        "answerable": True,
        "language": "en",
        "source_groups": [["docs/source.md"]],
        "claims": [
            {"id": "score", "any_of": ["0.8"]},
            {"id": "qualification", "any_of": ["not a calibrated probability"]},
        ],
    }
    reply = {
        "answer": "The sensor score is 0.8.",
        "abstained": False,
        "citations": [{"source_path": "docs/source.md"}],
    }
    result = assess(case, reply, "OK")
    assert not result["correct"] and result["primary_sources"]


@pytest.mark.parametrize("status", ["FAIL", "SKIP_TIME_BUDGET"])
def test_failed_or_skipped_execution_is_not_counted_as_a_successful_refusal(status):
    assert not assess({"answerable": False}, {"abstained": True}, status)["correct"]


def test_empty_context_schema_can_express_refusal_without_invalid_empty_enum():
    schema = selection_schema({})
    assert schema["properties"]["facts"]["maxItems"] == 0
    assert "enum" not in schema["properties"]["facts"]["items"]


def test_existing_evidence_is_never_overwritten(tmp_path):
    path = tmp_path / "evidence.json"
    write_new(path, {"status": "FAIL"})
    with pytest.raises(FileExistsError):
        write_new(path, {"status": "PASS"})
    assert json.loads(path.read_text())["status"] == "FAIL"


def test_missing_model_is_rejected_without_inference_or_download():
    calls = []

    class Client:
        def get(self, url):
            calls.append(url)
            return type(
                "Reply",
                (),
                {"raise_for_status": lambda self: None, "json": lambda self: {"models": []}},
            )()

    with pytest.raises(ValueError, match="Missing local model"):
        assert_installed(
            Client(),
            {
                "ollama_url": "http://127.0.0.1:11434",
                "models": [{"name": "unavailable:8b", "digest": "a" * 64}],
            },
        )
    assert calls == ["http://127.0.0.1:11434/api/tags"]
