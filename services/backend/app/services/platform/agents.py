import json
import os
import re
from typing import Any, Dict, Optional, Type

import httpx
import logfire
from pydantic import BaseModel, Field
from pydantic_ai import Agent, PromptedOutput

try:
    from pydantic_ai.models.openai import OpenAIChatModel as OpenAIModel
except ImportError:  # pragma: no cover - pydantic-ai < 1.x fallback
    from pydantic_ai.models.openai import OpenAIModel

from pydantic_ai.providers.openai import OpenAIProvider

from app.core.config import settings

# Reasoning-capable models spend part of max_tokens on internal reasoning tokens
# before emitting the final text; a small token budget can yield empty cover letters.
REASONING_MODEL_PATTERNS = (
    "kilo-auto",
    "qwen3",
    "gpt-oss",
    "reasoning",
    "deepseek-r1",
    "trinity",
    "glm-5",
    "minimax-m2",
)
_OPENAI_REASONING_RE = re.compile(r"(?:^|[/:-])o[134](?:$|[-:])", re.IGNORECASE)


def is_reasoning_model(model_name: str) -> bool:
    """Return True if the model identifier corresponds to a reasoning-capable model."""
    lowered = (model_name or "").lower()
    if any(pattern in lowered for pattern in REASONING_MODEL_PATTERNS):
        return True
    return bool(_OPENAI_REASONING_RE.search(lowered))


def resolve_max_tokens(
    model_name: str,
    is_remote: bool,
    provider_config: Optional[dict] = None,
) -> Optional[int]:
    """
    Determine the appropriate max_tokens setting for a model and provider.

    - Local Ollama uses OLLAMA_MAX_TOKENS (default 800), enough for the 150-250 words
      requested by LOCAL_LETTER_WORDS in every supported language.
    - NVIDIA NIM rejects max_completion_tokens so None is returned.
    - Reasoning models receive >= 1500 tokens (default LLM_REASONING_MAX_TOKENS=2000),
      respecting provider-specific output ceilings such as CLoD's 2000-token cap.
    - Standard non-reasoning remote models default to LLM_DEFAULT_MAX_TOKENS (1200)
      unless the provider config specifies an explicit override.
    """
    if not is_remote:
        return settings.OLLAMA_MAX_TOKENS

    if provider_config and provider_config.get("name") == "nvidia":
        return None

    default_tokens = getattr(settings, "LLM_DEFAULT_MAX_TOKENS", 1200)
    if not isinstance(default_tokens, int) or isinstance(default_tokens, bool):
        default_tokens = 1200

    reasoning_tokens = getattr(settings, "LLM_REASONING_MAX_TOKENS", 2000)
    if not isinstance(reasoning_tokens, int) or isinstance(reasoning_tokens, bool):
        reasoning_tokens = 2000

    max_output = provider_config.get("max_output_tokens") if provider_config else None
    if not isinstance(max_output, int) or isinstance(max_output, bool):
        max_output = None

    if provider_config:
        model_overrides = provider_config.get("model_max_tokens")
        if isinstance(model_overrides, dict) and model_name in model_overrides:
            override = model_overrides[model_name]
            if isinstance(override, int) and not isinstance(override, bool):
                return min(override, max_output) if max_output else override

    provider_max = provider_config.get("max_tokens") if provider_config else None
    if not isinstance(provider_max, int) or isinstance(provider_max, bool):
        provider_max = None

    if is_reasoning_model(model_name):
        target = min(reasoning_tokens, max_output) if max_output else reasoning_tokens
        if provider_max is not None:
            if provider_max < 1500:
                return target
            return min(provider_max, max_output) if max_output else provider_max
        return target

    if provider_max is not None:
        return min(provider_max, max_output) if max_output else provider_max

    return min(default_tokens, max_output) if max_output else default_tokens


# Hook to fix Groq compatibility issue (unexpected service_tier field)
async def strip_service_tier_hook(response: httpx.Response):
    if response.status_code == 200:
        try:
            await response.aread()
            if b"service_tier" in response.content:
                data = response.json()
                if "service_tier" in data:
                    del data["service_tier"]
                    response._content = json.dumps(data).encode("utf-8")
        except Exception:
            pass


# Hook for anonymous OpenAI-compatible tiers (e.g. OVHcloud anonymous endpoint)
# that reject any Authorization header.
async def strip_auth_header_hook(request: httpx.Request):
    request.headers.pop("authorization", None)


def create_custom_openai_provider(
    base_url: str,
    api_key: Optional[str] = None,
    strip_auth_header: bool = False,
) -> OpenAIProvider:
    """
    Create an OpenAIProvider with Groq response normalization and optional
    Authorization header stripping for anonymous keyless endpoints.
    """
    is_anonymous = strip_auth_header or not (api_key and api_key.strip())
    event_hooks: dict = {"response": [strip_service_tier_hook]}
    if is_anonymous:
        event_hooks["request"] = [strip_auth_header_hook]
        # Non-empty placeholder prevents AsyncOpenAI from reading OPENAI_API_KEY env;
        # the request hook removes the Authorization header before transmission.
        effective_api_key = "anonymous"
    else:
        effective_api_key = api_key

    client = httpx.AsyncClient(event_hooks=event_hooks, timeout=120.0)
    return OpenAIProvider(
        base_url=base_url, api_key=effective_api_key, http_client=client
    )


def extra_body_settings(provider_config: Optional[dict]) -> dict:
    """Model settings with the request fields that only this provider needs."""
    extra_body = (provider_config or {}).get("extra_body")
    return {"extra_body": extra_body} if extra_body else {}


# Configure Logfire
logfire.configure(token=os.getenv("LOGFIRE_TOKEN"), send_to_logfire="if-token-present")

# --- Models ---


class ContactInfo(BaseModel):
    name: Optional[str] = Field("", description="Full name of the candidate")
    first_name: Optional[str] = Field("", description="First name of the candidate")
    surname: Optional[str] = Field("", description="Surname/last name of the candidate")
    email: Optional[str] = Field("", description="Email address")
    phone: Optional[str] = Field("", description="Phone number")
    linkedin: Optional[str] = Field("", description="LinkedIn profile URL")
    website: Optional[str] = Field("", description="Personal website or portfolio URL")
    address: Optional[str] = Field(
        "", description="Physical address or location (City, State)"
    )
    address_street: Optional[str] = Field("", description="Street address")
    address_postcode: Optional[str] = Field("", description="Postcode/Zip code")
    address_city: Optional[str] = Field("", description="City")
    address_country: Optional[str] = Field("", description="Country")


class JobDetails(BaseModel):
    job_description: str
    job_title: str
    company: str
    requirements: list[str]
    user_name: str
    user_skills: str
    context_text: Optional[str] = None


class CoverLetterResult(BaseModel):
    content: str = Field(..., description="The generated cover letter text")
    model_name: str = Field(
        "unknown", description="Name of the model that generated this"
    )


# --- Prompts ---

# The writing rules live in app/services/cover_letter/style_guide.py and are part of
# the user prompt, because they depend on the language of the letter.
WRITER_SYSTEM_PROMPT = (
    "You are an experienced career coach who writes cover letters that sound human "
    "and are tailored to one job. Follow the rules in the request exactly. "
    "Return only the letter."
)

# --- Agents ---


def create_extraction_agent(
    model_name: str = "llama3.2:1b", base_url: str = "http://ollama:11434/v1"
) -> Agent:
    """
    Creates an agent for extracting contact info.
    Uses OpenAIModel for both Local (Ollama) and Remote (OpenRouter) as Ollama supports OpenAI API.
    """

    if "ollama" in base_url or "localhost" in base_url:
        # Local Ollama via OpenAI API
        if not base_url.endswith("/v1"):
            base_url = f"{base_url}/v1"

        provider = create_custom_openai_provider(base_url=base_url, api_key="ollama")
        model = OpenAIModel(model_name=model_name, provider=provider)
    else:
        # Remote OpenRouter
        provider = create_custom_openai_provider(
            base_url="https://openrouter.ai/api/v1",
            api_key=os.getenv("OPENROUTER_API_KEY"),
        )
        model = OpenAIModel(model_name=model_name, provider=provider)

    agent = Agent(
        model,
        output_type=ContactInfo,
        system_prompt=(
            "You are an expert HR data parser. Extract contact information from the provided resume text. "
            "Return JSON matching the schema. If a field is missing, return an empty string."
        ),
    )
    return agent


def create_json_agent(
    provider_config: Dict[str, Any], output_type: Type[BaseModel], system_prompt: str
) -> Agent:
    """
    Creates an agent that returns a validated Pydantic object.

    The schema is part of the prompt, because not every provider supports tools.
    """
    provider = create_custom_openai_provider(
        base_url=provider_config["base_url"],
        api_key=provider_config.get("api_key"),
        strip_auth_header=bool(provider_config.get("strip_auth_header", False)),
    )
    return Agent(
        OpenAIModel(model_name=provider_config["model_1"], provider=provider),
        output_type=PromptedOutput(output_type),
        system_prompt=system_prompt,
        model_settings={"temperature": 0.0, **extra_body_settings(provider_config)},
    )


def create_writing_agent(
    model_name: str, is_remote: bool = False, provider_config: Optional[dict] = None
) -> Agent:
    """
    Creates an agent for writing cover letters with optimized parameters for speed.
    Allows dynamic provider configuration for failover.
    """
    if not is_remote:
        # Local Ollama
        host = os.getenv("OLLAMA_HOST", "http://ollama:11434")
        if not host.endswith("/v1"):
            host = f"{host}/v1"

        provider = create_custom_openai_provider(base_url=host, api_key="ollama")
        model = OpenAIModel(model_name=model_name, provider=provider)
    elif provider_config:
        # Dynamic Remote Provider (Groq, OpenRouter, NVIDIA, or Tier-3 Failover)
        provider = create_custom_openai_provider(
            base_url=provider_config["base_url"],
            api_key=provider_config.get("api_key"),
            strip_auth_header=bool(provider_config.get("strip_auth_header", False)),
        )
        model = OpenAIModel(model_name=model_name, provider=provider)
    else:
        # Fallback to default OpenRouter (legacy behavior)
        provider = create_custom_openai_provider(
            base_url="https://openrouter.ai/api/v1",
            api_key=os.getenv("OPENROUTER_API_KEY"),
        )
        model = OpenAIModel(model_name=model_name, provider=provider)

    model_settings: dict = {
        "temperature": 0.7,
        "top_p": 0.9,
        **extra_body_settings(provider_config if is_remote else None),
    }

    resolved_max_tokens = resolve_max_tokens(model_name, is_remote, provider_config)
    if resolved_max_tokens is not None:
        model_settings["max_tokens"] = resolved_max_tokens
        if not is_remote:
            # pydantic-ai sends the limit as `max_completion_tokens`, which Ollama
            # ignores. Ollama's OpenAI-compatible API only honours `max_tokens`.
            model_settings["extra_body"] = {"max_tokens": resolved_max_tokens}

    agent = Agent(
        model,
        output_type=str,
        system_prompt=WRITER_SYSTEM_PROMPT,
        model_settings=model_settings,
    )
    return agent
