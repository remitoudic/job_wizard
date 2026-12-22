"""Job Brief Unit Tests (issue #21): matching, sharing, fallback and rewriting."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.config import settings
from app.services.cover_letter.crewai_workflow import run_crewai_generation
from app.services.cover_letter.job_brief import (
    JobBrief,
    RequirementMatch,
    format_brief,
    verify_brief,
)
from app.services.cover_letter.llm_service import LLMService
from app.services.cover_letter.style_guide import STYLES, get_salutation

CV = "Senior Engineer at Northwind (2017 to now). Kafka pipeline, 900k events per day."
JOB = "TechFlow needs Kafka skills. Contact: Anna Weber."
GOOD = STYLES["english"].example


@pytest.fixture(autouse=True)
def _brief_enabled(monkeypatch):
    monkeypatch.setattr(settings, "JOB_BRIEF_ENABLED", True)


def _brief(**changes):
    data = {
        "challenge": "Track parcels live",
        "tone": "friendly",
        "contact_person": "Anna Weber",
        "matches": [
            RequirementMatch(requirement="Kafka", evidence="900k events at Northwind"),
            RequirementMatch(requirement="Go", evidence=None),
        ],
    }
    return JobBrief(**{**data, **changes})


def test_invented_evidence_and_contact_are_removed():
    invented = RequirementMatch(requirement="Kafka", evidence="At Google, 5m events")
    brief = _brief(matches=[invented] * 9, contact_person="Max Muster")
    verified = verify_brief(brief, JOB, CV)
    assert [m.evidence for m in verified.matches] == [None] * 5
    assert verified.contact_person is None
    assert verify_brief(_brief(), JOB, CV) == _brief()
    assert verify_brief(_brief(contact_person="Anna"), JOB, CV).contact_person is None


def test_requirements_without_evidence_stay_out_of_the_prompt():
    text = format_brief(_brief())
    assert "900k events at Northwind" in text
    assert "Go" not in text


@pytest.mark.parametrize("language", list(STYLES))
def test_personal_salutation_survives_cleaning(language):
    letter = f"{get_salutation(language, 'Anna Weber')}\n\nText."
    assert "Anna Weber" in letter
    assert LLMService.clean_model_output(f"Junk\n{letter}") == letter


@pytest.mark.parametrize("brief, steps", [(None, 3), (_brief(), 2)])
def test_crewai_skips_the_analyst_when_a_brief_exists(brief, steps):
    crew = MagicMock()
    crew.kickoff.return_value = "Letter."
    with (
        patch(
            "app.services.cover_letter.crewai_workflow.Crew", return_value=crew
        ) as crew_class,
        patch("app.services.cover_letter.crewai_workflow.Agent"),
        patch("app.services.cover_letter.crewai_workflow.Task") as task,
        patch("app.services.cover_letter.crewai_workflow.get_llm_for_agent"),
        patch(
            "app.services.cover_letter.crewai_workflow.get_candidate_configs",
            return_value=[{"name": "groq", "model_1": "m", "api_key": "k"}],
        ),
    ):
        run_crewai_generation("Job", "Engineer", "Acme", [], brief=brief)
    assert len(crew_class.call_args.kwargs["tasks"]) == steps
    assert len(crew_class.call_args.kwargs["agents"]) == steps
    drafting = task.call_args_list[1].kwargs["description"]
    assert ("900k events at Northwind" in drafting) is bool(brief)
    assert ("Dear Anna Weber," in drafting) is bool(brief)


def _agent(*texts):
    agent = MagicMock()
    agent.run = AsyncMock(
        side_effect=[
            t if isinstance(t, Exception) else MagicMock(output=t) for t in texts
        ]
    )
    return agent


async def _generate(create_brief, remote, local=None, context=CV + GOOD):
    """Run one generation. The CV supports all facts of the example letter."""
    with (
        patch.object(LLMService, "_save_alternative"),
        patch(
            "app.services.cover_letter.llm_service.create_writing_agent",
            return_value=remote,
        ),
        patch(
            "app.services.cover_letter.crewai_workflow.run_crewai_generation",
            side_effect=RuntimeError("off"),
        ) as crew,
        patch("app.services.cover_letter.llm_service.create_job_brief", create_brief),
        patch(
            "app.services.cover_letter.llm_service.judge_letters",
            AsyncMock(side_effect=RuntimeError("off")),
        ),
        patch(
            "app.services.cover_letter.llm_service.pubsub_manager.notify", AsyncMock()
        ) as notify,
    ):
        service = LLMService()
        service.local_writer = local or _agent(RuntimeError("off"))
        service.provider_service = MagicMock()
        service.provider_service.get_provider_config.return_value = {
            "name": "groq",
            "model_1": "groq-1",
            "api_key": "k",
        }
        service.provider_service.get_nvidia_config.return_value = None
        text, source, _ = await service.generate_cover_letter(
            job_description=JOB,
            job_title="Engineer",
            company="TechFlow",
            requirements=[],
            job_id="job",
            context_text=context,
        )
    return text, source, crew, notify.call_args.args[0]


@pytest.mark.asyncio
async def test_one_brief_is_shared_by_all_models():
    create_brief = AsyncMock(return_value=_brief())
    remote, local = _agent(GOOD), _agent(GOOD)
    _, _, crew, _ = await _generate(create_brief, remote, local)
    create_brief.assert_awaited_once()
    for agent in (remote, local):
        assert "900k events at Northwind" in agent.run.call_args.args[0]
    assert crew.call_args.args[-1] == _brief()


@pytest.mark.asyncio
async def test_no_brief_is_requested_when_disabled(monkeypatch):
    monkeypatch.setattr(settings, "JOB_BRIEF_ENABLED", False)
    create_brief = AsyncMock(return_value=_brief())
    await _generate(create_brief, _agent(GOOD))
    create_brief.assert_not_called()


async def _never(*_):
    await asyncio.sleep(5)


@pytest.mark.asyncio
@pytest.mark.parametrize("create", [AsyncMock(side_effect=ValueError()), _never])
async def test_generation_continues_without_a_brief(create, monkeypatch):
    monkeypatch.setattr(settings, "JOB_BRIEF_TIMEOUT_SECONDS", 0.05)
    remote = _agent(GOOD)
    text, _, _, _ = await _generate(create, remote)
    prompt = remote.run.call_args.args[0]
    assert GOOD in text
    assert JOB in prompt
    assert "MATCHED EVIDENCE" not in prompt


NO_BRIEF = AsyncMock(side_effect=ValueError())
INVENTED = GOOD.replace("40%", "85%")


@pytest.mark.asyncio
async def test_letter_with_invented_number_is_rewritten():
    remote = _agent(INVENTED, GOOD)
    text, _, _, event = await _generate(NO_BRIEF, remote)
    assert "85" in remote.run.call_args_list[1].args[0].split("CORRECTION:")[1]
    assert "85%" not in text
    assert event["unverified_facts"] == []


@pytest.mark.asyncio
async def test_letter_that_stays_wrong_loses_against_a_correct_one():
    remote, local = _agent(INVENTED, INVENTED), _agent(GOOD)
    text, source, _, _ = await _generate(NO_BRIEF, remote, local)
    assert source.startswith("Ollama")
    assert "85%" not in text


@pytest.mark.asyncio
async def test_user_is_warned_when_only_a_doubtful_letter_exists():
    remote = _agent(INVENTED, RuntimeError("quota"))
    text, _, _, event = await _generate(NO_BRIEF, remote)
    assert "85%" in text
    assert event["unverified_facts"] == ["85"]


@pytest.mark.asyncio
async def test_facts_are_not_checked_without_a_cv():
    remote = _agent(INVENTED)
    _, _, _, event = await _generate(NO_BRIEF, remote, context=None)
    assert remote.run.await_count == 1
    assert event["unverified_facts"] == []


@pytest.mark.asyncio
async def test_slow_rewrite_keeps_the_first_letter():
    remote = _agent(INVENTED)
    first = remote.run.side_effect

    async def run(prompt):
        if "CORRECTION:" in prompt:
            await asyncio.sleep(5)
        return next(first)

    remote.run = run
    with patch("app.services.cover_letter.llm_service._REWRITE_TIMEOUT_SECONDS", 0.05):
        text, _, _, event = await _generate(NO_BRIEF, remote)
    assert "85%" in text
    assert event["unverified_facts"] == ["85"]
