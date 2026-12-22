"""Rule-based letter check Unit Tests (issue #19)."""

import pytest

from app.services.cover_letter.quality_checks import check_letter, detect_language
from app.services.cover_letter.style_guide import STYLES

LANGUAGES = list(STYLES)


def _codes(body, language="english", company="TechFlow", **kwargs):
    return [issue.code for issue in check_letter(body, language, company, **kwargs)]


@pytest.mark.parametrize("language", LANGUAGES)
def test_good_letters_pass_in_every_language(language):
    assert _codes(STYLES[language].example, language) == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_wrong_language_is_found(language):
    for other in LANGUAGES:
        if other != language:
            assert "language" in _codes(STYLES[language].example, other)


@pytest.mark.parametrize(
    "change, code",
    [
        (lambda t: t[: len(t) // 3] + ".", "too_short"),
        (lambda t: t + " " + t, "too_long"),
        (lambda t: t.replace("TechFlow", "the company"), "company_missing"),
        (lambda t: t.replace("Hiring Manager", "[Name of Manager]"), "placeholder"),
        (lambda t: t.replace("I would welcome", "I am thrilled by"), "banned_phrase"),
        (lambda t: t.rstrip("."), "incomplete"),
    ],
)
def test_each_problem_is_reported(change, code):
    assert _codes(change(STYLES["english"].example)) == [code]


@pytest.mark.parametrize(
    "company", ["TechFlow GmbH", "TechFlow, Inc.", "techflow", "Tech-Flow Ltd", ""]
)
def test_company_is_found_despite_legal_form_and_spelling(company):
    assert _codes(STYLES["english"].example, company=company) == []


def test_requested_length_can_be_changed():
    short = " ".join(STYLES["english"].example.split()[:180]) + "."
    assert _codes(short, words=(150, 250)) == []


def test_language_of_a_very_short_text_is_unknown():
    assert detect_language("Guten Tag") is None
