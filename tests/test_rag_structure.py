"""Regression examples independent of development question wording and project values."""

import json

import pytest

from src.rag.context import complete_selection, coverage_gaps, prepare_context
from src.rag.contextual import selector_blocks


def pack_for(questions, selected, others=()):
    texts = [*selected, *others]
    return {
        "facts": {str(i): {"text": text, "passage_id": "p"} for i, text in enumerate(texts)},
        "passages": {"p": {"source_path": "sensors.md", "section": "Sensors"}},
        "aspects": [{"question": q, "paragraphs": ["other"]} for q in questions],
    }


def test_grouping_is_lossless_and_smaller_even_for_identical_text():
    pack = pack_for(["Pressure"], ["Temperature and flow."] * 9)
    pack["passages"]["r"] = {"source_path": "rover.md", "section": "Probe"}
    pack["facts"]["8"]["passage_id"] = "r"
    ids = {f"e{i}": k for i, k in enumerate(pack["facts"])}
    result = selector_blocks(pack, ids)
    restored = {
        alias: {"text": v, "passage_id": key}
        for key, block in result.items()
        for alias, v in block["facts"].items()
    }
    assert restored == {alias: pack["facts"][k] for alias, k in ids.items()}
    assert result["r"]["source_path"] == "rover.md"
    assert len(json.dumps([list(ids), result])) < len(json.dumps(restored))


def test_same_query_ranks_once_per_preparation():
    seen = []

    def rank(config, passages, question):
        seen.append(question)
        return passages

    for _ in range(2):
        prepare_context(
            {},
            [],
            "Sensor temperature",
            make_passages=lambda _: {"p": {"quote": "The current temperature is unknown."}},
            rerank=rank,
        )
    assert seen == ["Sensor temperature"] * 2


@pytest.mark.parametrize(
    ("evidence", "valid"),
    [
        ("Telemetry.csv has shape 2 345 × 37.", True),
        ("Telemetry.csv has shape 24 x 8.", True),
        ("Image resolution 24 x 8.", False),
        ("Telemetry.csv has size 24 bytes.", False),
    ],
)
def test_file_shape_is_scoped_to_dimensions(evidence, valid):
    qs = ["Rows", "column count", "compression"]
    p = pack_for(qs, [evidence])
    p["facts"]["context"] = {"text": "Rows, column count and compression.", "passage_id": "other"}
    gaps = coverage_gaps({}, p, "Rows and column count and compression", ["0"])
    assert "aspect_2" in gaps
    assert ("aspect_1" not in gaps) is valid


@pytest.mark.parametrize(
    ("second", "ok"),
    [
        ("wind: Decision=no; Reason=broken vane", True),
        ("wind: Decision=no; Reason=low voltage", False),
        ("heat: Decision=no; Reason=broken vane", False),
        ("wind is a separate observation.", False),
    ],
)
def test_both_reasons_requires_two_distinct_keyed_explanations(second, ok):
    qs = ["Why heat", "Why wind", "Both reasons"]
    p = pack_for(qs, ["heat: Decision=no; Reason=low voltage", second])
    p["facts"]["context"] = {"text": "Both reasons.", "passage_id": "other"}
    assert (
        "aspect_2" not in coverage_gaps({}, p, "Why heat and why wind? Both reasons", ["0", "1"])
    ) is ok


def test_qualification_requires_same_passage_and_unique_match():
    p = pack_for(
        ["Sensor release", "altitude restrictions"],
        ["Sensor release for aircraft."],
        ["Altitude must be limited above 4 km.", "Other altitude restrictions must apply."],
    )
    assert complete_selection(p, ["0"]) == ["0", "2"]
    p["facts"]["1"]["text"] = "Altitude restrictions must be stated."
    assert complete_selection(p, ["0"]) == ["0"]
    p["passages"]["other"] = {"source_path": "irrelevant.md", "section": "Notes"}
    p["facts"]["1"]["passage_id"] = "other"
    assert complete_selection(p, ["0"]) == ["0", "2"]


def test_documented_licence_is_never_guessed():
    p = pack_for(["Map name", "licence"], ["Map name is Atlas."], ["Published under Apache-2.0."])
    assert complete_selection(p, ["0"]) == ["0", "1"]
    p["facts"]["1"]["text"] = "Terms depend on the author."
    assert complete_selection(p, ["0"]) == ["0"]
    p["facts"]["1"]["text"] = "MIT License"
    p["facts"]["1"]["passage_id"] = "other"
    assert complete_selection(p, ["0"]) == ["0"]


def test_calibration_requirement_can_be_bilingual_but_remains_verbatim():
    p = pack_for(
        ["Sensor range", "calibration requirement"],
        ["Sensor range is specified.", "Sensor error is small."],
        ["Przed montażem wymaga kalibracji."],
    )
    assert complete_selection(p, ["0", "1"]) == ["0", "1", "2"]
    assert p["facts"]["2"]["text"] == "Przed montażem wymaga kalibracji."
