"""Cross-topic guards for multi-source choices."""

from src.rag.context import complete_selection, coverage_gaps


def sample(questions, texts):
    return {
        "passages": {
            "aa": {"source_path": "station.md", "section": "Run"},
            "ab": {"source_path": "station.md", "section": "Run"},
            "b": {"source_path": "sister.md", "section": "Run"},
        },
        "facts": {
            str(i): {"passage_id": parent, "text": text} for i, (parent, text) in enumerate(texts)
        },
        "aspects": [{"question": q, "paragraphs": ["ab"]} for q in questions],
    }


def test_structural_metadata_requires_same_source_and_section():
    p = sample(
        ["Sample rows", "column counts", "licence"],
        [
            ("aa", "Sample metadata for one scene."),
            ("ab", "The file scene.tsv has size 220 × 17."),
            ("ab", "Redistribution under MIT License."),
            ("b", "Another file signals.tsv has size 250 × 18."),
        ],
    )
    assert complete_selection(p, ["0"]) == ["0", "1", "2"]
    p["passages"]["ab"]["section"] = "Other run"
    assert complete_selection(p, ["0"]) == ["0"]


def test_repeated_measurement_in_another_section_is_not_an_operating_constraint():
    p = sample(
        ["Sensor offset", "calibration limitations"],
        [
            ("aa", "Sensor offset is three pixels."),
            ("aa", "Measured in shade."),
            ("b", "A calibration reference manual is attached."),
            ("aa", "Sensor wymaga kalibracji przed montażem."),
        ],
    )
    assert complete_selection(p, ["0", "1", "2"]) == ["0", "1", "2", "3"]


def test_checksums_only_for_the_asked_subject_in_a_selected_paragraph():
    p = sample(
        ["Camera output", "archive identifiers"],
        [
            ("aa", "Camera output is on tape."),
            ("aa", "Archive checksum is retained."),
            ("aa", "Transport hash expires."),
            ("b", "Archive hash is deleted."),
        ],
    )
    assert complete_selection(p, ["0"]) == ["0", "1"]
    p["facts"]["2"]["text"] = "The archive checksum is missing."
    assert complete_selection(p, ["0"]) == ["0"]


def test_distinct_decisions_are_not_two_reasons_for_the_same_exclusion():
    p = sample(
        ["Why heat", "Why motion", "Both reasons"],
        [
            ("aa", "heat: Decision=excluded; Reason=broken vane"),
            ("aa", "motion: Decision=label; Reason=derived signal"),
        ],
    )
    assert "aspect_2" in coverage_gaps({}, p, "Why heat and why motion? Both reasons", ["0", "1"])


def test_ranking_a_negative_condition_does_not_authorize_another_source():
    p = sample(
        ["Probe data", "wireless sensor"],
        [("aa", "Probe data and sensor input."), ("ab", "Wireless mode is not permitted.")],
    )
    assert complete_selection(p, ["0"]) == ["0", "1"]
    p["passages"]["ab"]["source_path"] = "unrelated.md"
    assert complete_selection(p, ["0"]) == ["0"]
