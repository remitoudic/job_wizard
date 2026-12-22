"""
Prompt Context Unit Tests (issue #14)

Every model must receive the job description and the relevant parts of the CV.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.api.routes.cover_letter import generate_cover_letter
from app.api.validation.schemas import CoverLetterRequest
from app.core.config import settings
from app.services.cover_letter.llm_service import LLMService
from app.services.cover_letter.prompt_context import (
    clean_job_text,
    fit_cv_text,
    truncate_text,
)

from app.services.cover_letter.style_guide import (
    LOCAL_LETTER_WORDS,
    STYLES,
    writing_rules,
)

JOB = "You will build event pipelines in Kafka for our logistics platform."


def _agent() -> MagicMock:
    agent = MagicMock()
    agent.run = AsyncMock(return_value=MagicMock(output="Dear Hiring Manager,\n\nHi."))
    return agent


async def _prompts(**overrides) -> dict:
    """Run a generation with mocked models and return the prompt each one received."""
    local, agents = _agent(), {}

    def create_agent(model_name, **_):
        return agents.setdefault(model_name, _agent())

    request = {
        "job_description": JOB,
        "job_title": "Engineer",
        "company": "Acme",
        "requirements": [],
        "job_id": "job",
        **overrides,
    }
    with (
        patch(
            "app.services.cover_letter.llm_service.create_writing_agent",
            side_effect=create_agent,
        ),
        patch(
            "app.services.cover_letter.crewai_workflow.run_crewai_generation",
            return_value="Dear Hiring Manager,\n\nHi.",
        ),
        patch.object(LLMService, "_save_alternative"),
        patch(
            "app.services.cover_letter.llm_service.pubsub_manager.notify", AsyncMock()
        ),
    ):
        service = LLMService()
        service.local_writer = local
        service.provider_service = MagicMock()
        service.provider_service.get_provider_config.return_value = {
            "name": "groq",
            "model_1": "groq-1",
            "model_2": "groq-2",
            "api_key": "sk-test",
        }
        service.provider_service.get_nvidia_config.return_value = {
            "name": "nvidia",
            "model_1": "nvidia-1",
        }
        await service.generate_cover_letter(**request)
        for task in list(service.background_tasks):
            await task

    used = {name: agent for name, agent in agents.items() if agent.run.called}
    return {
        name: agent.run.call_args.args[0]
        for name, agent in {"local": local, **used}.items()
    }


@pytest.mark.asyncio
async def test_every_model_gets_job_description_and_skills_without_requirements():
    prompts = await _prompts(user_skills="Python, Kafka", context_text="Acme, 5 years")
    assert set(prompts) == {"local", "groq-1", "groq-2", "nvidia-1"}
    for prompt in prompts.values():
        assert JOB in prompt
        assert "Python, Kafka" in prompt
        assert "Acme, 5 years" in prompt
        assert "See description" not in prompt


@pytest.mark.asyncio
async def test_empty_fields_are_omitted():
    prompt = (await _prompts())["groq-1"]
    assert "CANDIDATE SKILLS" not in prompt
    assert "KEY REQUIREMENTS" not in prompt
    assert "CANDIDATE BACKGROUND" not in prompt


@pytest.mark.asyncio
async def test_limits_are_configurable_per_model_type(monkeypatch):
    monkeypatch.setattr(settings, "PROMPT_JOB_MAX_CHARS", 500)
    monkeypatch.setattr(settings, "LOCAL_PROMPT_JOB_MAX_CHARS", 100)
    prompts = await _prompts(job_description="word " * 1000)
    assert 90 <= prompts["groq-1"].count("word ") <= 100
    assert 15 <= prompts["local"].count("word ") <= 20


def test_long_cv_keeps_recent_experience_and_skills():
    old_jobs = "\n".join(f"- Old job {i} at Company {i}" for i in range(300))
    cv = f"Experience:\n- Lead at Acme (2024 to now)\n{old_jobs}\n\nSkills: Kafka, Go"
    fitted = fit_cv_text(cv, 1000)
    assert len(fitted) <= 1000
    assert "Lead at Acme" in fitted
    assert fitted.endswith("Skills: Kafka, Go")
    assert "Old job 299" not in fitted


@pytest.mark.parametrize(
    "skills",
    [
        "## Technical Skills\n\n- Kafka\n- Go",
        "Kenntnisse\nKafka, Go",
        "SKILLS\nKafka\nGo",
    ],
)
def test_skills_section_is_found_in_uploaded_cvs(skills):
    filler = "Worked on things.\n" * 200
    fitted = fit_cv_text(f"Jane\n{filler}\n{skills}\n\n## Hobbies\nChess", 1000)
    assert len(fitted) <= 1000
    assert "Kafka" in fitted and "Go" in fitted
    assert "Chess" not in fitted


def test_short_cv_is_unchanged():
    assert fit_cv_text("Skills: Go\nAcme", 100) == "Skills: Go\nAcme"


def test_truncate_text_keeps_whole_words_within_the_limit():
    assert truncate_text("alpha beta gamma delta", 18) == "alpha beta [...]"
    assert truncate_text("short", 18) == "short"
    assert len(truncate_text("x" * 50, 20)) <= 20


def test_clean_job_text_removes_html():
    raw = "<p>Your tasks</p><ul><li>Use <b>Kafka</b></li><li>Write tests</li></ul>"
    assert clean_job_text(raw) == "Your tasks\nUse Kafka\nWrite tests"
    assert clean_job_text("Latency < 5 ms & uptime > 99%") == (
        "Latency < 5 ms & uptime > 99%"
    )
    assert clean_job_text(None) == ""


@pytest.mark.asyncio
@pytest.mark.parametrize("sent, expected", [("", "Kafka, Go"), ("Rust", "Rust")])
async def test_route_fills_skills_from_stored_cv(sent, expected):
    client = MagicMock(start_workflow=AsyncMock())
    request = CoverLetterRequest(
        job_description={
            "title": "Engineer",
            "company": "Acme",
            "description": JOB,
            "requirements": [],
            "url": "",
        },
        user_skills=sent,
        context_text=json.dumps(
            {"contact": {"name": "Jane"}, "summary": "Hi", "skills": ["Kafka", "Go"]}
        ),
    )
    with patch(
        "app.api.routes.cover_letter.get_temporal_client",
        AsyncMock(return_value=client),
    ):
        await generate_cover_letter(request)

    data = client.start_workflow.call_args.args[1]
    assert data["user_skills"] == expected
    assert ("Skills: Kafka, Go" in data["context_text"]) is bool(sent)


@pytest.mark.asyncio
@pytest.mark.parametrize("language", list(STYLES))
async def test_every_prompt_uses_the_shared_style_guide(language):
    prompts = await _prompts(language=language)
    assert writing_rules(language, LOCAL_LETTER_WORDS) in prompts["local"]
    assert STYLES[language].example not in prompts["local"]
    for name in ("groq-1", "groq-2", "nvidia-1"):
        assert writing_rules(language) in prompts[name]
        assert STYLES[language].example in prompts[name]
