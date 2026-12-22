"""Evaluation set, judge and edit statistics Unit Tests (issue #19). No LLM calls."""

import json
import re
from collections import Counter
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.benchmarks import evaluate_letters as evaluation
from app.benchmarks.user_edits import (
    find_selected_letter,
    kept_share,
    summarize_edits,
)
from app.services.cover_letter.letter_judge import judge_letters
from app.services.cover_letter.style_guide import STYLES

CONFIG = {"name": "groq", "base_url": "https://x", "api_key": "k", "model_1": "m"}


def test_evaluation_set_is_balanced_and_has_no_contact_data():
    cases = evaluation.load_cases()
    assert Counter(case["language"] for case in cases) == dict.fromkeys(STYLES, 5)
    assert len({case["id"] for case in cases}) == 20
    text = json.dumps(cases, ensure_ascii=False)
    assert not re.search(r"\S+@\S+|https?://|\+\d{2}", text)


def test_cases_can_be_filtered_by_language():
    assert len(evaluation.load_cases(["german"])) == 5


def _example_case():
    """A case whose CV supports every fact in the English example letter."""
    case = evaluation.load_cases(["english"])[0]
    return {**case, "company": "TechFlow", "cv": STYLES["english"].example}


def _writer(text, finish_reason="stop"):
    result = MagicMock(output=text)
    result.response.finish_reason = finish_reason
    return MagicMock(run=AsyncMock(return_value=result))


@pytest.mark.asyncio
@pytest.mark.parametrize("reason, issues", [("stop", []), ("length", ["incomplete"])])
async def test_evaluate_case_reports_checks_without_letter_text(reason, issues):
    case = _example_case()
    example = STYLES["english"].example
    with patch.object(
        evaluation, "create_writing_agent", return_value=_writer(example, reason)
    ):
        row = await evaluation.evaluate_case(case, CONFIG, judge=None)
    assert row["issues"] == issues
    assert "reconciliation" not in json.dumps(row)


@pytest.mark.asyncio
async def test_evaluate_case_survives_model_and_judge_errors():
    case = _example_case()
    broken = MagicMock(run=AsyncMock(side_effect=TimeoutError()))
    with patch.object(evaluation, "create_writing_agent", return_value=broken):
        row = await evaluation.evaluate_case(case, CONFIG, judge=None)
    assert row["error"] == "TimeoutError"

    writer = _writer(STYLES["english"].example)
    with (
        patch.object(evaluation, "create_writing_agent", return_value=writer),
        patch.object(evaluation, "judge_letters", AsyncMock(side_effect=ValueError())),
    ):
        row = await evaluation.evaluate_case(case, CONFIG, judge=CONFIG)
    assert row["judge_error"] == "ValueError"
    assert row["issues"] == []


@pytest.mark.asyncio
async def test_evaluation_can_use_a_brief_and_correct_facts():
    case = _example_case()
    good = case["cv"]
    writer = MagicMock()
    writer.run = AsyncMock(
        side_effect=[
            MagicMock(output=good.replace("40%", "85%")),
            MagicMock(output=good),
        ]
    )
    with (
        patch.object(evaluation, "create_writing_agent", return_value=writer),
        patch.object(
            evaluation, "create_job_brief", AsyncMock(side_effect=ValueError())
        ) as create_brief,
    ):
        row = await evaluation.evaluate_case(case, CONFIG, None, True, True)
    create_brief.assert_awaited_once()
    assert row["brief_error"] == "ValueError"
    assert row["issues"] == []


def test_summary_and_comparison():
    def row(language, issues, relevance):
        scores = {"relevance": relevance, "evidence": 4, "accuracy": 5, "tone": 3}
        return {"language": language, "issues": issues, "scores": scores}

    before = evaluation.summarize([row("german", ["too_short"], 2)])
    after = evaluation.summarize(
        [
            row("german", [], 4),
            row("english", ["incomplete"], 3),
            {"language": "english", "error": "TimeoutError"},
        ]
    )
    assert after["all"]["passed"] == 1
    assert after["all"]["errors"] == 1
    assert after["all"]["scores"]["relevance"] == 3.5
    assert after["english"]["issues"] == {"incomplete": 1}
    report = evaluation.format_report(after, before)
    assert "1/1 (+1)" in report
    assert "4.00 (+2.00)" in report


@pytest.mark.asyncio
@pytest.mark.parametrize("numbers, valid", [([2, 1], True), ([1], False)])
async def test_judge_returns_one_score_per_letter_in_order(numbers, valid):
    scores = [MagicMock(letter=n, relevance=n) for n in numbers]
    agent = MagicMock()
    agent.run = AsyncMock(return_value=MagicMock(output=MagicMock(scores=scores)))
    with patch(
        "app.services.cover_letter.letter_judge.create_json_agent", return_value=agent
    ):
        if not valid:
            with pytest.raises(ValueError):
                await judge_letters(["A", "B"], "job", "cv", CONFIG)
            return
        result = await judge_letters(["A", "B"], "job", "cv", CONFIG)
    assert [score.letter for score in result] == [1, 2]


def _letter(model, timestamp="t1", letter="I build reliable systems.\n\n[Your Name]"):
    return {"model": model, "timestamp": timestamp, "letter": letter}


def test_selected_letter_must_be_certain():
    letters = [_letter("Groq (a)"), _letter("Ollama (b)")]
    final = {"model": "Groq (a)", "timestamp": "t1"}
    assert find_selected_letter(letters, final) is letters[0]
    assert find_selected_letter([letters[0], letters[0]], final) is None
    assert find_selected_letter(letters, {"model": "Groq (a)"}) is None
    legacy = {"model": "gpt-4o", "timestamp": "t1"}
    assert find_selected_letter([_letter("gpt-4o")], legacy) is None


def test_kept_share():
    assert kept_share("one two three four", "one two three four") == 1.0
    assert kept_share("one two three four", "one two three five") == 0.75
    assert kept_share("Text [Your Name]", "Text") == 1.0


def test_edit_summary_groups_by_model():
    final = {"model": "Groq (a)", "timestamp": "t1", "body": "I build systems."}
    summary = summarize_edits(
        [([_letter("Groq (a)")], final), ([_letter("gpt-4o")], {}), (None, None)]
    )
    assert summary["Groq (a)"]["letters"] == 1
    assert 0 < summary["Groq (a)"]["kept"] < 1
    assert len(summary) == 1
