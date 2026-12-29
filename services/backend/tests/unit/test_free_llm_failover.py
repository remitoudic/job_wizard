"""
Unit tests for Issue #10: Configurable free LLM failover providers,
anonymous Authorization header stripping, reasoning-safe max_tokens,
production GDPR privacy gating, and CV parser failover.
"""

import asyncio
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.services.cover_letter.llm_service import LLMService
from app.services.cv_refresh.cv_parsers.cv_parser_service import (
    CVData,
    CVParserService,
)
from app.services.platform.agents import (
    create_custom_openai_provider,
    create_writing_agent,
    is_reasoning_model,
    resolve_max_tokens,
)
from app.services.platform.llm_provider_service import (
    LLMProviderService,
    classify_provider_error,
)


def _make_settings(**overrides):
    """Build a realistic settings namespace without MagicMock truthiness pitfalls."""
    defaults = {
        "ENVIRONMENT": "development",
        "OLLAMA_HOST": "http://ollama:11434",
        "OLLAMA_MODEL": "qwen3:4b-instruct-2507-q4_K_M",
        "GROQ_API_KEY": "",
        "GROQ_BASE_URL": "https://api.groq.com/openai/v1",
        "GROQ_MODEL_1": "llama-3.3-70b-versatile",
        "GROQ_MODEL_2": "openai/gpt-oss-120b",
        "GROQ_MAX_TOKENS": None,
        "OPENROUTER_API_KEY": "",
        "OPENROUTER_BASE_URL": "https://openrouter.ai/api/v1",
        "OPENROUTER_MODEL": "arcee-ai/trinity-mini:free",
        "OPENROUTER_MODEL_2": "qwen/qwen3-next-80b-a3b-instruct:free",
        "OPENROUTER_MAX_TOKENS": None,
        "NVIDIA_API_KEY": "",
        "NVIDIA_MODEL_1": "deepseek-ai/deepseek-v4.1-flash",
        "NVIDIA_MODEL_2": "poolside/laguna-xs-2.1",
        "NVIDIA_MODEL_3": "nvidia/nemotron-3.5-lightning-30b-a3b",
        "NVIDIA_MODEL_4": "openai/gpt-oss-20b",
        "AXFORGE_API_KEY": "",
        "AXFORGE_BASE_URL": "https://api.axforge.ai/v1",
        "AXFORGE_MODEL_1": "qwen3.8-27b",
        "AXFORGE_MODEL_2": "qwen3.8-flash-next",
        "AXFORGE_MAX_TOKENS": 2000,
        "CLOD_API_KEY": "",
        "CLOD_BASE_URL": "https://api.clod.io/v1",
        "CLOD_MODEL_1": "clod/gemma-4-31b-it",
        "CLOD_MODEL_2": "clod/qwen3p5-9b",
        "CLOD_MAX_TOKENS": 1500,
        "CLOD_MAX_OUTPUT_TOKENS": 2000,
        "OVH_ENABLED": False,
        "OVH_API_KEY": "",
        "OVH_BASE_URL": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
        "OVH_MODEL_1": "Meta-Llama-3_3-70B-Instruct",
        "OVH_MODEL_2": "Qwen3.8-27B",
        "OVH_MAX_TOKENS": 1800,
        "KILO_ENABLED": False,
        "KILO_API_KEY": "anonymous",
        "KILO_BASE_URL": "https://api.kilo.ai/api/gateway",
        "KILO_MODEL_1": "kilo-auto/free",
        "KILO_MODEL_2": "",
        "KILO_MAX_TOKENS": 2000,
        "LLM_FAILOVER_ORDER": "groq,openrouter,axforge,clod,ovh,kilo",
        "EXTRA_FAILOVER_PROVIDERS": "",
        "LLM_DEFAULT_MAX_TOKENS": 1200,
        "LLM_REASONING_MAX_TOKENS": 2000,
        "ALLOW_PROMPT_LOGGING_PROVIDERS": False,
        "ALLOW_KEYLESS_PROVIDERS_IN_PRODUCTION": False,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def _make_mock_agent(
    output_text="Dear Hiring Manager,\n\nI am excited to apply.\n\nSincerely,\n[Your Name]",
    delay=0.01,
    fail=False,
    error_msg="Error",
):
    agent = MagicMock()

    async def run_fn(*args, **kwargs):
        await asyncio.sleep(delay)
        if fail:
            raise Exception(error_msg)
        res = MagicMock()
        res.output = output_text
        res.usage.return_value = MagicMock(
            request_tokens=50, response_tokens=100, total_tokens=150
        )
        return res

    agent.run = AsyncMock(side_effect=run_fn)
    return agent


def _make_semaphore_mock(locked=False):
    sem = MagicMock()
    sem.locked.return_value = locked
    sem.__aenter__ = AsyncMock(return_value=None)
    sem.__aexit__ = AsyncMock(return_value=None)
    return sem


# --- 1. Multi-tier failover chain, ordering & cooldowns ---


def test_failover_chain_progression_and_cooldown():
    fake_settings = _make_settings(
        ENVIRONMENT="development",
        GROQ_API_KEY="gsk-test",
        OPENROUTER_API_KEY="or-test",
        AXFORGE_API_KEY="ax-test",
        CLOD_API_KEY="clod-test",
        OVH_ENABLED=True,
        KILO_ENABLED=True,
    )
    with patch("app.services.platform.llm_provider_service.settings", fake_settings):
        service = LLMProviderService()
        chain = service.get_failover_chain()
        assert [p["name"] for p in chain] == [
            "groq",
            "openrouter",
            "axforge",
            "clod",
            "ovh",
            "kilo",
        ]
        # Tier-1/2 are racers; Tier-3 providers are failover-only
        assert chain[0]["failover_only"] is False
        assert chain[1]["failover_only"] is False
        for tier3 in chain[2:]:
            assert tier3["failover_only"] is True

        assert service.get_active_provider() == "groq"

        for expected_next, failed in [
            ("openrouter", "groq"),
            ("axforge", "openrouter"),
            ("clod", "axforge"),
            ("ovh", "clod"),
            ("kilo", "ovh"),
        ]:
            service.report_rate_limit(failed)
            assert service.get_active_provider() == expected_next

        # Once Groq cooldown expires, Groq becomes active again
        service.report_rate_limit("groq", reset_time=time.time() - 10)
        assert service.get_active_provider() == "groq"


def test_custom_failover_order_and_extra_providers():
    extra = json.dumps(
        [
            {
                "name": "eu-custom",
                "base_url": "https://llm.example.eu/v1",
                "api_key": "eu-key",
                "model_1": "llama-3.3-70b",
                "failover_only": True,
                "prompt_logging": False,
            }
        ]
    )
    fake_settings = _make_settings(
        ENVIRONMENT="production",
        GROQ_API_KEY="gsk-test",
        AXFORGE_API_KEY="ax-test",
        LLM_FAILOVER_ORDER="axforge,eu-custom,groq",
        EXTRA_FAILOVER_PROVIDERS=extra,
    )
    with patch("app.services.platform.llm_provider_service.settings", fake_settings):
        service = LLMProviderService()
        chain = service.get_failover_chain()
        assert [p["name"] for p in chain] == ["axforge", "eu-custom", "groq"]


# --- 2. Production GDPR / privacy gating ---


def test_production_gating_disables_prompt_logging_and_keyless_providers():
    base_kwargs = dict(
        ENVIRONMENT="production",
        GROQ_API_KEY="gsk-test",
        OPENROUTER_API_KEY="or-test",
        NVIDIA_API_KEY="nv-test",
        AXFORGE_API_KEY="ax-test",
        CLOD_API_KEY="clod-test",
        OVH_ENABLED=True,
        OVH_API_KEY="",
        KILO_ENABLED=True,
        ALLOW_PROMPT_LOGGING_PROVIDERS=False,
        ALLOW_KEYLESS_PROVIDERS_IN_PRODUCTION=False,
    )
    with patch(
        "app.services.platform.llm_provider_service.settings",
        _make_settings(**base_kwargs),
    ):
        service = LLMProviderService()
        names = [p["name"] for p in service.get_failover_chain()]
        assert names == ["groq", "axforge", "clod"]
        assert service.get_nvidia_config() is None

    # Authenticated OVH (with OVH_API_KEY) is allowed in production
    with patch(
        "app.services.platform.llm_provider_service.settings",
        _make_settings(**{**base_kwargs, "OVH_API_KEY": "ovh-paid-key"}),
    ):
        service = LLMProviderService()
        names = [p["name"] for p in service.get_failover_chain()]
        assert "ovh" in names
        ovh_cfg = service.get_provider_config("ovh")
        assert ovh_cfg["strip_auth_header"] is False
        assert ovh_cfg["keyless"] is False

    # Paid (non-:free) OpenRouter model remains enabled in production
    with patch(
        "app.services.platform.llm_provider_service.settings",
        _make_settings(
            **{
                **base_kwargs,
                "OPENROUTER_MODEL": "arcee-ai/trinity-mini:free",
                "OPENROUTER_MODEL_2": "meta-llama/llama-3.3-70b-instruct",
            }
        ),
    ):
        service = LLMProviderService()
        or_cfg = service.get_provider_config("openrouter")
        assert or_cfg["model_1"] == "meta-llama/llama-3.3-70b-instruct"
        assert or_cfg["model_2"] == ""
        # Thinking would use up the token limit before the letter is written
        assert or_cfg["extra_body"] == {"reasoning": {"enabled": False}}

    # Explicit opt-in flags unlock prompt-logging and keyless providers in production
    with patch(
        "app.services.platform.llm_provider_service.settings",
        _make_settings(
            **{
                **base_kwargs,
                "ALLOW_PROMPT_LOGGING_PROVIDERS": True,
                "ALLOW_KEYLESS_PROVIDERS_IN_PRODUCTION": True,
            }
        ),
    ):
        service = LLMProviderService()
        names = [p["name"] for p in service.get_failover_chain()]
        assert names == ["groq", "openrouter", "axforge", "clod", "ovh", "kilo"]
        assert service.get_nvidia_config() is not None


# --- 3. Anonymous Authorization header stripping ---


@pytest.mark.asyncio
async def test_create_custom_openai_provider_strips_auth_header_for_anonymous(
    monkeypatch,
):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-should-not-leak")
    recorded_headers = []

    def handler(request: httpx.Request) -> httpx.Response:
        recorded_headers.append(dict(request.headers))
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-test",
                "object": "chat.completion",
                "created": 1,
                "model": "Meta-Llama-3_3-70B-Instruct",
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": "ok"},
                        "finish_reason": "stop",
                    }
                ],
            },
        )

    transport = httpx.MockTransport(handler)

    # Case A: empty api_key / strip_auth_header=True -> Authorization header stripped
    anon_provider = create_custom_openai_provider(
        base_url="https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
        api_key="",
        strip_auth_header=True,
    )
    anon_provider._client._client._transport = transport
    await anon_provider.client.chat.completions.create(
        model="Meta-Llama-3_3-70B-Instruct",
        messages=[{"role": "user", "content": "hello"}],
    )
    assert len(recorded_headers) == 1
    assert "authorization" not in {k.lower() for k in recorded_headers[0]}

    # Case B: real api_key and strip_auth_header=False -> Bearer header preserved
    auth_provider = create_custom_openai_provider(
        base_url="https://api.axforge.ai/v1",
        api_key="ax-secret-key",
        strip_auth_header=False,
    )
    auth_provider._client._client._transport = transport
    await auth_provider.client.chat.completions.create(
        model="qwen3.8-27b",
        messages=[{"role": "user", "content": "hello"}],
    )
    assert len(recorded_headers) == 2
    lowered = {k.lower(): v for k, v in recorded_headers[1].items()}
    assert lowered.get("authorization") == "Bearer ax-secret-key"


# --- 4. Reasoning-safe max_tokens & empty-output guard ---


def test_reasoning_model_detection_and_max_tokens_resolution():
    assert is_reasoning_model("kilo-auto/free") is True
    assert is_reasoning_model("Qwen3.8-27B") is True
    assert is_reasoning_model("openai/gpt-oss-120b") is True
    assert is_reasoning_model("clod/trinity-mini") is True
    assert is_reasoning_model("llama-3.3-70b-versatile") is False
    assert is_reasoning_model("Meta-Llama-3_3-70B-Instruct") is False
    assert is_reasoning_model("qwen/qwen2.5-coder-32b-instruct") is False

    # Reasoning remote model gets >= 1500 tokens even when provider didn't override max_tokens
    assert (
        resolve_max_tokens(
            "Qwen3.8-27B",
            is_remote=True,
            provider_config={"name": "ovh", "base_url": "https://x", "api_key": ""},
        )
        >= 1500
    )
    assert (
        resolve_max_tokens(
            "openai/gpt-oss-120b",
            is_remote=True,
            provider_config={
                "name": "groq",
                "base_url": "https://api.groq.com/openai/v1",
                "api_key": "k",
            },
        )
        >= 1500
    )
    # Non-reasoning remote model keeps LLM_DEFAULT_MAX_TOKENS (1200)
    assert (
        resolve_max_tokens(
            "llama-3.3-70b-versatile",
            is_remote=True,
            provider_config={
                "name": "groq",
                "base_url": "https://api.groq.com/openai/v1",
                "api_key": "k",
            },
        )
        == 1200
    )
    # NVIDIA omits max_tokens; local Ollama uses OLLAMA_MAX_TOKENS
    assert (
        resolve_max_tokens(
            "meta/llama-4-maverick-17b-128e-instruct",
            is_remote=True,
            provider_config={"name": "nvidia"},
        )
        is None
    )
    assert resolve_max_tokens("google/gemma-4-E2B-it", is_remote=False) == 800

    # Agent wiring check
    reasoning_agent = create_writing_agent(
        model_name="kilo-auto/free",
        is_remote=True,
        provider_config={
            "name": "kilo",
            "base_url": "https://api.kilo.ai/api/gateway",
            "api_key": "anonymous",
            "max_tokens": 2000,
        },
    )
    assert reasoning_agent.model_settings["max_tokens"] == 2000


@pytest.mark.asyncio
async def test_llm_service_rejects_empty_reasoning_output_and_fails_over():
    fake_settings = _make_settings(
        ENVIRONMENT="development",
        GROQ_API_KEY="gsk-test",
        OVH_ENABLED=True,
    )
    with (
        patch("app.services.platform.llm_provider_service.settings", fake_settings),
        patch(
            "app.services.cover_letter.llm_service.create_writing_agent"
        ) as mock_create,
        patch(
            "app.services.cover_letter.crewai_workflow.run_crewai_generation",
            side_effect=Exception("CrewAI skipped in unit test"),
        ),
    ):
        provider_service = LLMProviderService()
        service = LLMService()
        service.provider_service = provider_service
        service.ollama_semaphore = _make_semaphore_mock(locked=True)

        def agent_factory(model_name, **kwargs):
            if model_name in ("llama-3.3-70b-versatile", "openai/gpt-oss-120b"):
                # Empty output + 429 rate limit
                return _make_mock_agent(fail=True, error_msg="429 Too Many Requests")
            return _make_mock_agent(
                output_text="Dear Hiring Manager,\n\nGenerated via OVH anonymous.\n\nSincerely,\n[Your Name]"
            )

        mock_create.side_effect = agent_factory

        # Also test direct empty output rejection before failover
        empty_agent = _make_mock_agent(output_text="   \nSincerely,\n[Your Name]")
        mock_create.side_effect = [
            empty_agent,  # groq model 1 -> empty -> rejected
            _make_mock_agent(fail=True, error_msg="429 rate limit"),  # groq model 2
            _make_mock_agent(
                output_text="Dear Hiring Manager,\n\nRecovered cover letter from OVH."
            ),
        ]

        text, source, _ = await service.generate_cover_letter(
            job_description="Backend role",
            job_title="Python Engineer",
            company="Acme",
            requirements=["Python"],
            job_id="test-empty-output",
            user_name="Alice",
        )
        assert "Recovered cover letter from OVH" in text
        assert "Ovh" in source


# --- 5. Tier-3 providers are failover-only (not Race Mode) ---


@pytest.mark.asyncio
async def test_tier3_providers_are_failover_only_not_race_mode():
    fake_settings = _make_settings(
        ENVIRONMENT="development",
        GROQ_API_KEY="gsk-test",
        AXFORGE_API_KEY="ax-test",
        OVH_ENABLED=True,
    )
    with (
        patch("app.services.platform.llm_provider_service.settings", fake_settings),
        patch(
            "app.services.cover_letter.llm_service.create_writing_agent"
        ) as mock_create,
        patch(
            "app.services.cover_letter.crewai_workflow.run_crewai_generation",
            side_effect=Exception("CrewAI skipped in unit test"),
        ),
    ):
        provider_service = LLMProviderService()
        service = LLMService()
        service.provider_service = provider_service
        service.ollama_semaphore = _make_semaphore_mock(locked=True)

        created_calls = []

        def agent_factory(model_name, **kwargs):
            created_calls.append(
                (model_name, kwargs.get("provider_config", {}).get("name"))
            )
            if kwargs.get("provider_config", {}).get("name") == "groq":
                return _make_mock_agent(fail=True, error_msg="429 Rate Limit")
            return _make_mock_agent(
                output_text="Dear Hiring Manager,\n\nAxForge cover letter."
            )

        mock_create.side_effect = agent_factory

        text, source, _ = await service.generate_cover_letter(
            job_description="Build APIs",
            job_title="Backend Dev",
            company="EuroTech",
            requirements=["FastAPI"],
            job_id="test-failover-only",
            user_name="Bob",
        )

        assert "AxForge cover letter" in text
        assert "Axforge" in source
        # Attempt 1 ran Groq (model_1 + model_2); Attempt 2 ran AxForge model_1 ONLY
        assert created_calls == [
            ("llama-3.3-70b-versatile", "groq"),
            ("openai/gpt-oss-120b", "groq"),
            ("qwen3.8-27b", "axforge"),
        ]


# --- 6. CV parser failover on 429 & Ollama fallback ---


@pytest.mark.asyncio
async def test_cv_parser_failover_on_429_and_ollama_fallback():
    valid_cv_json = json.dumps(
        {
            "contact": {
                "name": "Jane Doe",
                "email": "jane@example.com",
                "phone": "+33 6 00 00 00 00",
                "linkedin": "",
                "address": "Paris",
            },
            "summary": "Senior Backend Engineer",
            "experiences": [
                {
                    "title": "Engineer",
                    "company": "Acme",
                    "location": "Paris",
                    "start_date": "2022",
                    "end_date": "Present",
                    "description": "• Built APIs",
                }
            ],
            "education": [],
            "skills": ["Python"],
            "languages": ["English"],
        }
    )

    fake_settings = _make_settings(
        ENVIRONMENT="development",
        GROQ_API_KEY="gsk-test",
        AXFORGE_API_KEY="ax-test",
    )

    with (
        patch("app.services.platform.llm_provider_service.settings", fake_settings),
        patch(
            "app.services.cv_refresh.cv_parsers.cv_parser_service.llm_provider_service",
            LLMProviderService(),
        ) as svc,
        patch(
            "app.services.cv_refresh.cv_parsers.cv_parser_service.create_custom_openai_provider"
        ) as mock_provider,
        patch(
            "app.services.cv_refresh.cv_parsers.cv_parser_service.Agent"
        ) as mock_agent_cls,
    ):
        mock_provider.return_value = MagicMock()
        # Scenario A: Groq raises 429, AxForge succeeds
        groq_agent = MagicMock()
        groq_agent.run = AsyncMock(side_effect=Exception("429 Too Many Requests"))
        axforge_agent = MagicMock()
        axforge_agent.run = AsyncMock(return_value=MagicMock(output=valid_cv_json))
        mock_agent_cls.side_effect = [groq_agent, axforge_agent]

        parser = CVParserService()
        cv_data = await parser._structure_with_llm(
            "# Jane Doe\nSenior Backend Engineer"
        )

        assert isinstance(cv_data, CVData)
        assert cv_data.contact.name == "Jane Doe"
        assert len(cv_data.experiences) == 1
        assert svc.is_provider_rate_limited("groq") is True

        # Scenario B: Remaining cloud provider (AxForge) also fails 503 -> falls back to Ollama
        mock_agent_cls.side_effect = [
            MagicMock(run=AsyncMock(side_effect=Exception("503 Service Unavailable"))),
            MagicMock(run=AsyncMock(return_value=MagicMock(output=valid_cv_json))),
        ]
        cv_data_ollama = await parser._structure_with_llm("# Jane Doe\nFallback test")
        assert cv_data_ollama.contact.email == "jane@example.com"
        assert svc.is_provider_rate_limited("axforge") is True

        # Scenario C: Only Ollama remains and Ollama fails -> returns raw summary fallback
        mock_agent_cls.side_effect = [
            MagicMock(run=AsyncMock(side_effect=Exception("Connection refused")))
        ]
        raw_fallback = await parser._structure_with_llm("Raw CV content line")
        assert raw_fallback.summary == "Raw CV content line"
        assert raw_fallback.experiences == []


def test_classify_provider_error():
    assert (
        classify_provider_error(Exception("HTTP 429 Too Many Requests")) == "rate_limit"
    )
    assert (
        classify_provider_error(Exception("503 Service Unavailable")) == "server_error"
    )
    assert classify_provider_error(Exception("401 Unauthorized")) == "auth_error"
    assert classify_provider_error(Exception("404 model not found")) == "model_error"
    assert classify_provider_error(Exception("unexpected error")) == "unknown"
