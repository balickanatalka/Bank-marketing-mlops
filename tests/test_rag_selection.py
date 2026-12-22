"""Independent tests for missing aspects under the existing evidence budget."""

import pytest

from src.rag.context import complete_selection


def telemetry():
    return {
        "facts": {
            "time": {"passage_id": "a", "text": "Sampling occurs every ten seconds."},
            "limit": {"passage_id": "b", "text": "Maximum inlet pressure is 12 kPa."},
            "year": {"passage_id": "b", "text": "A sensor was fitted in 2035."},
        },
        "passages": {"a": {"source_path": "manual.md"}, "b": {"source_path": "manual.md"}},
        "aspects": [
            {"question": "Sampling interval", "paragraphs": ["a"]},
            {"question": "Maximum inlet pressure", "paragraphs": ["b"]},
        ],
    }


def test_complete_a_second_clause_from_an_already_selected_source():
    selected = ["time"]
    assert complete_selection(telemetry(), selected) == ["time", "limit"]
    assert selected == ["time"]
    assert complete_selection(telemetry(), ["time", "limit"]) == ["time", "limit"]


@pytest.mark.parametrize("reason", ["tie", "unranked", "different_document", "weak", "year"])
def test_do_not_extend_ambiguous_or_unrelated_evidence(reason):
    pack = telemetry()
    if reason == "tie":
        pack["facts"]["other"] = {"passage_id": "b", "text": "Maximum inlet pressure is 20 kPa."}
    elif reason == "unranked":
        pack["aspects"][1]["paragraphs"] = ["a"]
    elif reason == "different_document":
        pack["passages"]["b"]["source_path"] = "obsolete.md"
    elif reason == "weak":
        pack["aspects"][1]["question"] = "Inlet temperature"
    else:
        pack["aspects"][1]["question"] = "Sensor 2035"
    assert complete_selection(pack, ["time"]) == ["time"]


def test_never_replace_a_fact_or_exceed_the_existing_limit():
    pack = telemetry()
    for i in range(11):
        pack["facts"][str(i)] = {"passage_id": "a", "text": f"Sampling channel {i}."}
    selected = ["time", *map(str, range(11))]
    assert complete_selection(pack, selected) == selected


def test_no_rescue_from_unrelated_accepted_fact():
    assert complete_selection(telemetry(), ["year"]) == ["year"]
