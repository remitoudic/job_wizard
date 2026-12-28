"""
Letter Selection Unit Tests (issue #20)

The best letter becomes the primary one, not the first to arrive.
"""

import asyncio
import json
import logging
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.config import settings
from app.core.pubsub import PubSubManager
from app.services.cover_letter.letter_judge import LetterScore
from app.services.cover_letter.letter_selection import Candidate, select_letter
from app.services.cover_letter.llm_service import LLMService
from app.services.cover_letter.quality_checks import QualityIssue
from app.services.cover_letter.style_guide import STYLES

GOOD = STYLES["english"].example
INCOMPLETE = GOOD.rstrip(".")
CLICHE = GOOD.replace("I would welcome", "I am thrilled by")


def _score(number, value):
    return LetterScore(
        letter=number, relevance=value, evidence=value, accuracy=value, tone=value
    )


def _candidate(source, *codes):
    return Candidate(
        source, source, source, issues=[QualityIssue(c, "") for c in codes]
    )


async def _select(candidates, judge=None, timeout=1.0):
    selection = await select_letter(candidates, judge, timeout)
    return selection.winner.source, selection.reason


@pytest.mark.asyncio
async def test_judge_ranks_only_letters_that_passed():
    judge = AsyncMock(return_value=[_score(1, 3), _score(2, 5)])
    candidates = [_candidate("bad", "incomplete"), _candidate("a"), _candidate("b")]
    assert await _select(candidates, judge) == ("b", "judge")
    judge.assert_awaited_once_with(["a", "b"])
    assert [c.score for c in candidates] == [None, 15, 25]


@pytest.mark.asyncio
async def test_single_valid_letter_needs_no_judge():
    judge = AsyncMock()
    candidates = [_candidate("bad", "banned_phrase"), _candidate("a")]
    assert await _select(candidates, judge) == ("a", "only_choice")
    judge.assert_not_called()


async def _slow_judge(_):
    await asyncio.sleep(5)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "judge",
    [
        None,
        AsyncMock(side_effect=ValueError("secret letter text")),
        AsyncMock(return_value=[_score(1, 5)]),
        _slow_judge,
    ],
)
async def test_first_valid_letter_wins_without_a_judgement(judge, caplog):
    candidates = [_candidate("bad", "language"), _candidate("a"), _candidate("b")]
    assert await _select(candidates, judge, timeout=0.05) == ("a", "rules")
    assert all(c.score is None for c in candidates)
    assert "secret" not in caplog.text


@pytest.mark.asyncio
async def test_least_problems_win_when_no_letter_passed():
    candidates = [
        _candidate("language", "language"),
        _candidate("two minor", "too_short", "banned_phrase"),
        _candidate("one minor", "too_short"),
    ]
    assert await _select(candidates) == ("one minor", "least_problems")


# --- The race with selection ---


def _agent(text, delay):
    async def run(_):
        await asyncio.sleep(delay)
        if isinstance(text, Exception):
            raise text
        return MagicMock(output=text)

    return MagicMock(run=run)


async def _race(groq, nvidia, judge=None, window=0.2):
    """Race two mocked models given as (text, delay). Returns source, state, seconds."""
    agents = {"groq-1": _agent(*groq), "nvidia-1": _agent(*nvidia)}
    judge = judge or AsyncMock(side_effect=RuntimeError("off"))
    with (
        patch.object(settings, "LETTER_SELECTION_WINDOW_SECONDS", window),
        patch.object(LLMService, "_save_alternative"),
        patch.object(LLMService, "get_alternative", return_value=None),
        patch(
            "app.services.cover_letter.llm_service.create_writing_agent",
            side_effect=lambda model_name, **_: agents.get(model_name, MagicMock()),
        ),
        patch(
            "app.services.cover_letter.crewai_workflow.run_crewai_generation",
            side_effect=RuntimeError("off"),
        ),
        patch("app.services.cover_letter.llm_service.judge_letters", judge),
        patch.object(settings, "JOB_BRIEF_ENABLED", False),
        patch(
            "app.services.cover_letter.llm_service.pubsub_manager.notify", AsyncMock()
        ) as notify,
    ):
        service = LLMService()
        service.local_writer = _agent(RuntimeError("off"), 0)
        service.provider_service = MagicMock()
        service.provider_service.get_provider_config.return_value = {
            "name": "groq",
            "model_1": "groq-1",
            "api_key": "k",
        }
        service.provider_service.get_nvidia_config.return_value = {
            "name": "nvidia",
            "model_1": "nvidia-1",
        }
        start = time.perf_counter()
        _, source, _ = await service.generate_cover_letter(
            job_description="Job",
            job_title="Engineer",
            company="TechFlow",
            requirements=[],
            job_id="job",
            context_text=GOOD,
            custom_instructions="Mention my award",
        )
        seconds = time.perf_counter() - start
        for task in list(service.background_tasks):
            await task
    return source.split(" ")[0], [c.args[0] for c in notify.call_args_list], seconds


@pytest.mark.asyncio
async def test_better_slow_letter_beats_fast_one_and_ends_the_window_early():
    judge = AsyncMock(return_value=[_score(1, 3), _score(2, 5)])
    source, events, seconds = await _race((GOOD, 0.01), (GOOD, 0.1), judge, window=5)
    assert source == "Nvidia"
    assert seconds < 2
    assert "Mention my award" in judge.call_args.args[2]
    assert [e["status"] for e in events] == ["generating", "generating", "completed"]
    assert [a["source"] for a in events[-1]["alternatives"]][0] == "Groq (groq-1)"


@pytest.mark.asyncio
async def test_letter_with_a_problem_loses_against_a_valid_one():
    source, _, _ = await _race((CLICHE, 0.01), (GOOD, 0.1), window=5)
    assert source == "Nvidia"


@pytest.mark.asyncio
async def test_letters_after_the_window_become_alternatives():
    source, events, seconds = await _race((GOOD, 0.01), (GOOD, 0.6))
    assert source == "Groq"
    assert seconds < 0.5
    assert [e["status"] for e in events][-2:] == ["partial", "completed"]
    assert events[-1]["source"] == "Nvidia (nvidia-1)"
    # A page that reconnects only gets the last event, so it must hold the choice
    primary = events[-1]["primary"]
    assert primary["source"] == "Groq (groq-1)"
    assert primary["text"] == events[-2]["text"]
    assert primary["alternative_id"] == events[-2]["alternative_id"]


@pytest.mark.asyncio
async def test_first_usable_letter_is_taken_when_the_window_was_empty():
    source, _, _ = await _race((INCOMPLETE, 0.01), (GOOD, 0.4))
    assert source == "Nvidia"


@pytest.mark.asyncio
async def test_minor_problems_do_not_extend_the_window():
    source, _, seconds = await _race((CLICHE, 0.01), (GOOD, 0.8))
    assert source == "Groq"
    assert seconds < 0.6


@pytest.mark.asyncio
async def test_logs_contain_scores_but_no_letter_text(caplog):
    judge = AsyncMock(return_value=[_score(1, 3), _score(2, 5)])
    with caplog.at_level(logging.INFO):
        await _race((GOOD, 0.01), (GOOD, 0.05), judge, window=5)
    assert "'score': 25" in caplog.text
    assert "(judge)" in caplog.text
    assert "reconciliation" not in caplog.text


def test_live_notification_leaves_out_the_primary_letter():
    payload = {"job_id": "j", "status": "completed", "text": "B" * 3000}
    sent = PubSubManager()._serialize_notify_payload(
        {**payload, "primary": {"text": "A" * 6000}}
    )
    assert json.loads(sent) == payload
