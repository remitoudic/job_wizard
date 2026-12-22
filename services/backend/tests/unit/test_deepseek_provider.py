"""DeepSeek provider unit tests. No LLM calls."""

import json
from unittest.mock import patch

import httpx
import pytest
from pydantic import BaseModel
from pydantic_ai.providers.openai import OpenAIProvider

from app.services.cover_letter import crewai_workflow
from app.services.cv_refresh.cv_parsers import cv_parser_service as cv_module
from app.services.platform import agents
from app.services.platform.llm_provider_service import LLMProviderService
from tests.unit.test_free_llm_failover import _make_settings

SETTINGS = "app.services.platform.llm_provider_service.settings"
ORDER = "deepseek,groq,openrouter"
OFF = {"thinking": {"type": "disabled"}}


def _settings(**overrides):
    values = {
        "DEEPSEEK_API_KEY": "ds",
        "GROQ_API_KEY": "gq",
        "LLM_FAILOVER_ORDER": ORDER,
    }
    return _make_settings(**{**values, **overrides})


def test_deepseek_is_first_and_groq_takes_over():
    service = LLMProviderService()
    with patch(SETTINGS, _settings()):
        config = service.get_provider_config()
        assert (config["name"], config["model_1"]) == ("deepseek", "deepseek-flash")
        assert config["extra_body"] == OFF
        service.report_rate_limit("deepseek")
        assert service.get_active_provider() == "groq"


@pytest.mark.parametrize(
    "overrides, expected",
    [
        ({"DEEPSEEK_API_KEY": ""}, "groq"),
        ({"ENVIRONMENT": "production"}, "groq"),
        (
            {"ENVIRONMENT": "production", "DEEPSEEK_ALLOW_IN_PRODUCTION": True},
            "deepseek",
        ),
    ],
    ids=["no key", "production", "production with opt-in"],
)
def test_key_and_production_opt_in_are_needed(overrides, expected):
    with patch(SETTINGS, _settings(**overrides)):
        assert LLMProviderService().get_active_provider() == expected


def test_crewai_uses_deepseek_first():
    service = LLMProviderService()
    with (
        patch(SETTINGS, _settings()),
        patch.object(crewai_workflow, "settings", _settings()),
        patch.object(crewai_workflow, "llm_provider_service", service),
    ):
        names = [c["name"] for c in crewai_workflow.get_candidate_configs()]
        assert names[:2] == ["deepseek", "groq"]
        service.report_rate_limit("deepseek")
        names = [c["name"] for c in crewai_workflow.get_candidate_configs()]
        assert "deepseek" not in names


class _Answer(BaseModel):
    summary: str


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["deepseek", "groq"])
async def test_only_deepseek_requests_turn_thinking_off(provider):
    """Checks the requests that letters, comparisons and CVs really send."""
    requests = []

    def answer(request):
        requests.append((str(request.url), json.loads(request.content)))
        message = {"role": "assistant", "content": '{"summary": "Engineer"}'}
        choice = {"index": 0, "finish_reason": "stop", "message": message}
        body = {"id": "1", "object": "chat.completion", "created": 1, "model": "m"}
        return httpx.Response(200, json={**body, "choices": [choice]})

    def provider_with_mock(base_url, api_key=None, strip_auth_header=False):
        client = httpx.AsyncClient(transport=httpx.MockTransport(answer))
        return OpenAIProvider(base_url=base_url, api_key=api_key, http_client=client)

    service = LLMProviderService()
    key = {} if provider == "deepseek" else {"DEEPSEEK_API_KEY": ""}
    with (
        patch(SETTINGS, _settings(**key)),
        patch.object(agents, "create_custom_openai_provider", provider_with_mock),
        patch.object(cv_module, "create_custom_openai_provider", provider_with_mock),
        patch.object(cv_module, "llm_provider_service", service),
    ):
        config = service.get_provider_config()
        writer = agents.create_writing_agent(config["model_1"], True, config)
        await writer.run("Write")
        await agents.create_json_agent(config, _Answer, "Compare").run("Compare")
        cv = await cv_module.CVParserService()._structure_with_llm("CV")

    assert cv.summary == "Engineer"
    assert len(requests) == 3
    for url, body in requests:
        assert provider in url
        assert body.get("thinking") == (
            OFF["thinking"] if provider == "deepseek" else None
        )
