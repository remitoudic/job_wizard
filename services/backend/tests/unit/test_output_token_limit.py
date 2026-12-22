"""
Output Token Limit Unit Tests (issue #17)

The local model needs enough output tokens for the requested length, and a letter
cut off by the token limit must never be presented as finished.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.config import settings
from app.services.cover_letter.llm_service import LLMService
from app.services.platform.agents import create_writing_agent


def _result(text: str, finish_reason: str) -> MagicMock:
    result = MagicMock(output=text)
    result.response.finish_reason = finish_reason
    return result


def _agent(text: str, finish_reason: str) -> MagicMock:
    agent = MagicMock()
    agent.run = AsyncMock(return_value=_result(text, finish_reason))
    return agent


async def _generate(local: MagicMock, remote: MagicMock):
    with (
        patch(
            "app.services.cover_letter.llm_service.create_writing_agent",
            return_value=remote,
        ),
        patch(
            "app.services.cover_letter.crewai_workflow.run_crewai_generation",
            side_effect=RuntimeError("CrewAI disabled"),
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
            "model_1": "remote-1",
            "api_key": "sk-test",
        }
        service.provider_service.get_nvidia_config.return_value = None
        result = await service.generate_cover_letter(
            job_description="desc",
            job_title="title",
            company="company",
            requirements=[],
            job_id="job",
            user_name="Jane",
        )
    return result, service


def test_local_limit_is_configurable(monkeypatch):
    monkeypatch.setattr(settings, "OLLAMA_MAX_TOKENS", 950)
    agent = create_writing_agent("local-model", is_remote=False)
    assert agent.model_settings["max_tokens"] == 950


def test_local_limit_is_sent_in_the_field_ollama_honours():
    local = create_writing_agent("local-model", is_remote=False)
    assert local.model_settings["extra_body"] == {
        "max_tokens": settings.OLLAMA_MAX_TOKENS
    }

    config = {"name": "groq", "base_url": "https://example.com", "api_key": "sk-test"}
    remote = create_writing_agent("remote", is_remote=True, provider_config=config)
    assert "extra_body" not in remote.model_settings


@pytest.mark.asyncio
async def test_cut_off_local_letter_loses_to_a_complete_remote_letter():
    (text, source, _), service = await _generate(
        local=_agent("Dear Hiring Manager,\n\nI led the", "length"),
        remote=_agent("Dear Hiring Manager,\n\nComplete letter.", "stop"),
    )
    assert "Complete letter." in text
    assert source == "Groq (remote-1)"
    service.provider_service.report_rate_limit.assert_not_called()


@pytest.mark.asyncio
async def test_cut_off_remote_letter_is_rejected_without_provider_failover():
    (text, source, _), service = await _generate(
        local=_agent("Dear Hiring Manager,\n\nComplete letter.", "stop"),
        remote=_agent("Dear Hiring Manager,\n\nI led the", "length"),
    )
    assert "Complete letter." in text
    assert source.startswith("Ollama")
    service.provider_service.report_rate_limit.assert_not_called()


@pytest.mark.asyncio
async def test_only_cut_off_letters_raise_an_error():
    with pytest.raises(Exception, match="output token limit"):
        await _generate(
            local=_agent("Dear Hiring Manager,\n\nI led the", "length"),
            remote=_agent("Dear Hiring Manager,\n\nI led the", "length"),
        )


@pytest.mark.asyncio
async def test_length_is_requested_exactly_once():
    local = _agent("Dear Hiring Manager,\n\nComplete letter.", "stop")
    await _generate(local, _agent("Dear Hiring Manager,\n\nComplete letter.", "stop"))
    assert local.run.call_args.args[0].count("150 to 250 words") == 1
