"""Independent examples of result scope in comma-separated evaluation questions."""

import pytest

from src.rag.context import coverage_gaps, question_aspects


def gaps(question, selected):
    pack = {
        "facts": {
            "metadata": {
                "text": "Zbiór, na którym podano wyniki. Dataset split and scores.",
                "passage_id": "guide",
            },
            "value": {"text": selected, "passage_id": "measurement"},
        },
        "aspects": [
            {"question": part, "paragraphs": ["guide"]} for part in question_aspects(question)
        ],
    }
    return coverage_gaps({}, pack, question, ["value"])


def test_validation_measurement_supports_both_parts_of_scope_request():
    question = "Jaki był RMSE? Wskaż zbiór, na którym obliczono wyniki."
    assert not gaps(question, "RMSE on validation was 1.75.")


def test_english_split_request_with_polish_evidence():
    question = "What was MAE? State the split, report the scores."
    assert not gaps(question, "MAE na zbiorze treningowym wyniosło 2,35.")


@pytest.mark.parametrize(
    "selected",
    [
        "RMSE wynosi 1,75.",
        "Validation score 1.75.",
        "RMSE is available on validation.",
        "RMSE was 1.75. Validation begins in 2047.",
        "RMSE was 1.75; validation is planned.",
        "RMSE on validation is unknown for sensor82.",
        "RMSE on validation was not reported in 2047.",
    ],
)
def test_missing_or_unrelated_scope_cannot_cover_the_request(selected):
    question = "Jaki był RMSE? Wskaż zbiór, na którym obliczono wyniki."
    assert gaps(question, selected)


def test_unsupported_qualifier_is_still_required():
    question = "Jaki był RMSE? Wskaż zbiór, na którym obliczono wyniki oraz temperaturę."
    pack = {
        "facts": {
            "m": {"text": "RMSE on validation was 1.75.", "passage_id": "m"},
            "t": {"text": "Temperaturę opisano osobno.", "passage_id": "t"},
        },
        "aspects": [{"question": part} for part in question_aspects(question)],
    }
    assert coverage_gaps({}, pack, question, ["m"]) == ["aspect_3"]
