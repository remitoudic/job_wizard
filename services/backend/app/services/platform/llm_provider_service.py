import json
import time
from typing import Any, Dict, List, Optional

import logfire

from app.core.config import settings

ProviderType = str

# The free OpenRouter models think by default. That can use up the token limit
# before the letter is written.
OPENROUTER_EXTRA_BODY = {"reasoning": {"enabled": False}}


def classify_provider_error(error: Exception | str) -> str:
    """
    Classify a provider error to determine whether provider-level failover is warranted.

    Returns one of: "rate_limit", "server_error", "auth_error", "model_error", "unknown".
    """
    error_str = str(error).lower()

    if (
        "429" in error_str
        or "rate limit" in error_str
        or "too many requests" in error_str
    ):
        return "rate_limit"

    if (
        "502" in error_str
        or "503" in error_str
        or "504" in error_str
        or "server error" in error_str
        or "service unavailable" in error_str
        or "bad gateway" in error_str
    ):
        return "server_error"

    if (
        "401" in error_str
        or "unauthorized" in error_str
        or "403" in error_str
        or "forbidden" in error_str
    ):
        return "auth_error"

    if (
        "404" in error_str
        or "not found" in error_str
        or "deprecated" in error_str
        or "invalid model" in error_str
        or "does not exist" in error_str
    ):
        return "model_error"

    return "unknown"


class LLMProviderService:
    """
    Manages LLM providers, production privacy gating, and multi-tier failover
    when rate limits or provider outages are reached.
    """

    def __init__(self):
        self._rate_limit_until: Dict[str, float] = {}
        self._nvidia_disabled_until = 0.0
        # Rate limit cooldown in seconds
        self._default_cooldown = 3600

    # --- Safe settings helpers (handle MagicMock in tests cleanly) ---

    @staticmethod
    def _get_str_setting(name: str, default: str = "") -> str:
        val = getattr(settings, name, default)
        return val if isinstance(val, str) else default

    @staticmethod
    def _get_bool_setting(name: str, default: bool = False) -> bool:
        val = getattr(settings, name, default)
        return val if isinstance(val, bool) else default

    @staticmethod
    def _get_optional_int_setting(
        name: str, default: Optional[int] = None
    ) -> Optional[int]:
        val = getattr(settings, name, default)
        if isinstance(val, int) and not isinstance(val, bool):
            return val
        return default

    def _is_production(self) -> bool:
        return (
            self._get_str_setting("ENVIRONMENT", "development").lower() == "production"
        )

    def _allow_prompt_logging(self) -> bool:
        return self._get_bool_setting("ALLOW_PROMPT_LOGGING_PROVIDERS", False)

    def _allow_keyless_in_production(self) -> bool:
        return self._get_bool_setting("ALLOW_KEYLESS_PROVIDERS_IN_PRODUCTION", False)

    def _is_provider_eligible(self, cfg: Dict[str, Any]) -> bool:
        """Apply GDPR/production privacy gating to a configured provider."""
        if not self._is_production():
            return True

        if cfg.get("prompt_logging") and not self._allow_prompt_logging():
            return False

        if cfg.get("keyless") and not self._allow_keyless_in_production():
            return False

        return True

    def _build_groq_config(self) -> Dict[str, Any]:
        return {
            "name": "groq",
            "base_url": self._get_str_setting(
                "GROQ_BASE_URL", "https://api.groq.com/openai/v1"
            ),
            "api_key": self._get_str_setting("GROQ_API_KEY", ""),
            "model_1": self._get_str_setting("GROQ_MODEL_1", "openai/gpt-oss-120b"),
            "model_2": self._get_str_setting("GROQ_MODEL_2", "qwen/qwen3.8-27b"),
            "max_tokens": self._get_optional_int_setting("GROQ_MAX_TOKENS", None),
            "strip_auth_header": False,
            "failover_only": False,
            "prompt_logging": False,
            "keyless": False,
        }

    def _build_deepseek_config(self) -> Optional[Dict[str, Any]]:
        api_key = self._get_str_setting("DEEPSEEK_API_KEY", "")
        if not api_key:
            return None
        if self._is_production() and not self._get_bool_setting(
            "DEEPSEEK_ALLOW_IN_PRODUCTION", False
        ):
            return None

        return {
            "name": "deepseek",
            "base_url": self._get_str_setting(
                "DEEPSEEK_BASE_URL", "https://api.deepseek.com"
            ),
            "api_key": api_key,
            "model_1": self._get_str_setting("DEEPSEEK_MODEL_1", "deepseek-flash"),
            "model_2": self._get_str_setting("DEEPSEEK_MODEL_2", ""),
            "max_tokens": self._get_optional_int_setting("DEEPSEEK_MAX_TOKENS", None),
            # Thinking is on by default. It is slow and can use up the token limit
            # before the letter is written.
            "extra_body": {"thinking": {"type": "disabled"}},
            "strip_auth_header": False,
            "failover_only": False,
            "prompt_logging": False,
            "keyless": False,
        }

    def _build_openrouter_config(self) -> Optional[Dict[str, Any]]:
        api_key = self._get_str_setting("OPENROUTER_API_KEY", "")
        if not api_key:
            return None

        model_1 = self._get_str_setting(
            "OPENROUTER_MODEL", "nvidia/nemotron-3.5-super-vl:free"
        )
        model_2 = self._get_str_setting(
            "OPENROUTER_MODEL_2", "nvidia/nemotron-3.5-lightning:free"
        )

        # OpenRouter `:free` endpoints may log prompts for training; gate off in production.
        if self._is_production() and not self._allow_prompt_logging():
            models = [m for m in (model_1, model_2) if m and not m.endswith(":free")]
            if not models:
                return None
            model_1 = models[0]
            model_2 = models[1] if len(models) > 1 else ""

        return {
            "name": "openrouter",
            "base_url": self._get_str_setting(
                "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
            ),
            "api_key": api_key,
            "model_1": model_1,
            "model_2": model_2,
            "max_tokens": self._get_optional_int_setting("OPENROUTER_MAX_TOKENS", None),
            "extra_body": OPENROUTER_EXTRA_BODY,
            "strip_auth_header": False,
            "failover_only": False,
            "prompt_logging": False,
            "keyless": False,
        }

    def _build_provider_catalog(self) -> Dict[str, Dict[str, Any]]:
        """Build catalog of all configured and eligible OpenAI-compatible providers."""
        catalog: Dict[str, Dict[str, Any]] = {}

        deepseek_cfg = self._build_deepseek_config()
        if deepseek_cfg:
            catalog["deepseek"] = deepseek_cfg

        groq_cfg = self._build_groq_config()
        if groq_cfg["api_key"] and self._is_provider_eligible(groq_cfg):
            catalog["groq"] = groq_cfg

        openrouter_cfg = self._build_openrouter_config()
        if openrouter_cfg and self._is_provider_eligible(openrouter_cfg):
            catalog["openrouter"] = openrouter_cfg

        # EU GDPR-safe zero-retention tier-3 providers
        axforge_key = self._get_str_setting("AXFORGE_API_KEY", "")
        if axforge_key:
            axforge_cfg = {
                "name": "axforge",
                "base_url": self._get_str_setting(
                    "AXFORGE_BASE_URL", "https://api.axforge.ai/v1"
                ),
                "api_key": axforge_key,
                "model_1": self._get_str_setting("AXFORGE_MODEL_1", "qwen3.8-27b"),
                "model_2": self._get_str_setting(
                    "AXFORGE_MODEL_2", "qwen3.8-flash-next"
                ),
                "max_tokens": self._get_optional_int_setting(
                    "AXFORGE_MAX_TOKENS", 2000
                ),
                "strip_auth_header": False,
                "failover_only": True,
                "prompt_logging": False,
                "keyless": False,
            }
            if self._is_provider_eligible(axforge_cfg):
                catalog["axforge"] = axforge_cfg

        clod_key = self._get_str_setting("CLOD_API_KEY", "")
        if clod_key:
            clod_cfg = {
                "name": "clod",
                "base_url": self._get_str_setting(
                    "CLOD_BASE_URL", "https://api.clod.io/v1"
                ),
                "api_key": clod_key,
                "model_1": self._get_str_setting("CLOD_MODEL_1", "clod/gemma-4-31b-it"),
                "model_2": self._get_str_setting("CLOD_MODEL_2", "clod/qwen3p5-9b"),
                "max_tokens": self._get_optional_int_setting("CLOD_MAX_TOKENS", 1500),
                "max_output_tokens": self._get_optional_int_setting(
                    "CLOD_MAX_OUTPUT_TOKENS", 2000
                ),
                "strip_auth_header": False,
                "failover_only": True,
                "prompt_logging": False,
                "keyless": False,
            }
            if self._is_provider_eligible(clod_cfg):
                catalog["clod"] = clod_cfg

        # OVHcloud AI Endpoints: authenticated when OVH_API_KEY is set,
        # or anonymous keyless tier (rejects Authorization header) when OVH_ENABLED is True.
        ovh_key = self._get_str_setting("OVH_API_KEY", "")
        ovh_enabled = self._get_bool_setting("OVH_ENABLED", False)
        if ovh_key or ovh_enabled:
            is_keyless = not bool(ovh_key)
            ovh_cfg = {
                "name": "ovh",
                "base_url": self._get_str_setting(
                    "OVH_BASE_URL", "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1"
                ),
                "api_key": ovh_key,
                "model_1": self._get_str_setting(
                    "OVH_MODEL_1", "Meta-Llama-3_3-70B-Instruct"
                ),
                "model_2": self._get_str_setting("OVH_MODEL_2", "Qwen3.8-27B"),
                "max_tokens": self._get_optional_int_setting("OVH_MAX_TOKENS", 1800),
                "strip_auth_header": is_keyless,
                "failover_only": True,
                "prompt_logging": False,
                "keyless": is_keyless,
            }
            if self._is_provider_eligible(ovh_cfg):
                catalog["ovh"] = ovh_cfg

        # Kilo Code: keyless prompt-logging router; disabled in production unless opted in
        kilo_enabled = self._get_bool_setting("KILO_ENABLED", False)
        if kilo_enabled:
            kilo_key = self._get_str_setting("KILO_API_KEY", "anonymous")
            kilo_cfg = {
                "name": "kilo",
                "base_url": self._get_str_setting(
                    "KILO_BASE_URL", "https://api.kilo.ai/api/gateway"
                ),
                "api_key": kilo_key,
                "model_1": self._get_str_setting("KILO_MODEL_1", "kilo-auto/free"),
                "model_2": self._get_str_setting("KILO_MODEL_2", ""),
                "max_tokens": self._get_optional_int_setting("KILO_MAX_TOKENS", 2000),
                "strip_auth_header": not bool(kilo_key),
                "failover_only": True,
                "prompt_logging": True,
                "keyless": True,
            }
            if self._is_provider_eligible(kilo_cfg):
                catalog["kilo"] = kilo_cfg

        # Optional custom JSON-configured failover providers
        extra_raw = self._get_str_setting("EXTRA_FAILOVER_PROVIDERS", "").strip()
        if extra_raw:
            try:
                parsed = json.loads(extra_raw)
                if isinstance(parsed, list):
                    for item in parsed:
                        if not isinstance(item, dict):
                            continue
                        name = str(item.get("name", "")).strip().lower()
                        base_url = str(item.get("base_url", "")).strip()
                        model_1 = str(item.get("model_1", "")).strip()
                        if not (name and base_url and model_1):
                            continue
                        api_key = str(item.get("api_key", "") or "")
                        strip_auth = bool(
                            item.get("strip_auth_header", not bool(api_key))
                        )
                        extra_cfg = {
                            "name": name,
                            "base_url": base_url,
                            "api_key": api_key,
                            "model_1": model_1,
                            "model_2": str(item.get("model_2", "") or ""),
                            "max_tokens": item.get("max_tokens"),
                            "max_output_tokens": item.get("max_output_tokens"),
                            "strip_auth_header": strip_auth,
                            "failover_only": bool(item.get("failover_only", True)),
                            "prompt_logging": bool(item.get("prompt_logging", False)),
                            "keyless": bool(
                                item.get("keyless", not bool(api_key) or strip_auth)
                            ),
                        }
                        if self._is_provider_eligible(extra_cfg):
                            catalog[name] = extra_cfg
                else:
                    logfire.warning("EXTRA_FAILOVER_PROVIDERS must be a JSON list")
            except Exception as exc:
                logfire.warning("Invalid EXTRA_FAILOVER_PROVIDERS JSON", error=str(exc))

        return catalog

    def get_failover_chain(self) -> List[Dict[str, Any]]:
        """
        Return all configured and GDPR-eligible providers ordered by LLM_FAILOVER_ORDER.
        Any configured extra providers not named in LLM_FAILOVER_ORDER are appended after.
        """
        catalog = self._build_provider_catalog()
        order_str = self._get_str_setting(
            "LLM_FAILOVER_ORDER", "deepseek,groq,openrouter,axforge,clod,ovh,kilo"
        )
        ordered_names = [
            part.strip().lower() for part in order_str.split(",") if part.strip()
        ]

        chain: List[Dict[str, Any]] = []
        seen = set()

        for name in ordered_names:
            if name in catalog and name not in seen:
                chain.append(catalog[name])
                seen.add(name)

        for name, cfg in catalog.items():
            if name not in seen:
                chain.append(cfg)
                seen.add(name)

        return chain

    def is_provider_rate_limited(
        self, provider: str, now: Optional[float] = None
    ) -> bool:
        """Return True if the provider is currently inside a rate-limit cooldown window."""
        current_time = time.time() if now is None else now
        until = self._rate_limit_until.get(provider, 0.0)
        return current_time < until

    def get_available_providers(self) -> List[Dict[str, Any]]:
        """Return configured providers from the failover chain not currently rate-limited."""
        now = time.time()
        return [
            cfg
            for cfg in self.get_failover_chain()
            if not self.is_provider_rate_limited(cfg["name"], now=now)
        ]

    def get_active_provider(self) -> ProviderType:
        """Return the highest-priority configured provider that is not rate-limited."""
        now = time.time()
        chain = self.get_failover_chain()
        if not chain:
            return "groq"

        for cfg in chain:
            if not self.is_provider_rate_limited(cfg["name"], now=now):
                return cfg["name"]

        # All configured providers are rate-limited; pick the one whose cooldown ends soonest.
        soonest = min(chain, key=lambda c: self._rate_limit_until.get(c["name"], 0.0))
        return soonest["name"]

    def report_rate_limit(
        self, provider: ProviderType, reset_time: Optional[float] = None
    ) -> None:
        """Record a rate limit or provider outage cooldown for the given provider."""
        with logfire.span("Provider Rate Limit: {provider}", provider=provider):
            current_time = time.time()
            until = (
                reset_time
                if reset_time is not None
                else current_time + self._default_cooldown
            )
            self._rate_limit_until[provider] = until

            next_provider = self.get_active_provider()
            logfire.warning(
                "Rate limit reported for provider",
                provider=provider,
                active_provider_now=next_provider,
                downtime_seconds=round(max(0.0, until - current_time), 2),
            )

    def reset_rate_limits(self) -> None:
        """Clear all recorded provider rate-limit cooldowns."""
        self._rate_limit_until.clear()

    def get_provider_config(
        self, provider_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Get configuration for the specified or currently active provider.
        Falls back to the default Groq descriptor if no remote providers are configured.
        """
        target = provider_name or self.get_active_provider()
        catalog = self._build_provider_catalog()
        if target in catalog:
            return catalog[target]

        chain = self.get_failover_chain()
        if chain and provider_name is None:
            return chain[0]

        if target == "openrouter":
            return {
                "name": "openrouter",
                "base_url": self._get_str_setting(
                    "OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
                ),
                "api_key": self._get_str_setting("OPENROUTER_API_KEY", ""),
                "model_1": self._get_str_setting(
                    "OPENROUTER_MODEL", "nvidia/nemotron-3.5-super-vl:free"
                ),
                "model_2": self._get_str_setting(
                    "OPENROUTER_MODEL_2", "nvidia/nemotron-3.5-lightning:free"
                ),
                "max_tokens": self._get_optional_int_setting(
                    "OPENROUTER_MAX_TOKENS", None
                ),
                "extra_body": OPENROUTER_EXTRA_BODY,
                "strip_auth_header": False,
                "failover_only": False,
                "prompt_logging": False,
                "keyless": False,
            }

        return self._build_groq_config()

    def report_nvidia_failure(self, cooldown: Optional[float] = None):
        """Disable NVIDIA NIM temporarily when auth/quota errors occur."""
        current_time = time.time()
        self._nvidia_disabled_until = current_time + (
            cooldown if cooldown is not None else self._default_cooldown
        )
        logfire.warning(
            "NVIDIA NIM disabled due to auth/quota error",
            downtime_seconds=self._nvidia_disabled_until - current_time,
        )

    def get_nvidia_config(self) -> Dict[str, Any] | None:
        """
        Get NVIDIA NIM config if API key is present and allowed in current environment.
        NVIDIA is an independent race participant, not a failover target.
        Returns None if NVIDIA is unconfigured, temporarily disabled, or gated off in production.
        """
        api_key = self._get_str_setting("NVIDIA_API_KEY", "")
        if not api_key:
            return None
        if time.time() < self._nvidia_disabled_until:
            return None

        # NVIDIA hosted free endpoints log prompts for security/service improvement.
        if self._is_production() and not self._allow_prompt_logging():
            return None

        return {
            "name": "nvidia",
            "base_url": "https://integrate.api.nvidia.com/v1",
            "api_key": api_key,
            "model_1": self._get_str_setting(
                "NVIDIA_MODEL_1", "deepseek-ai/deepseek-v4.1-flash"
            ),
            "model_2": self._get_str_setting("NVIDIA_MODEL_2", ""),
            "model_3": self._get_str_setting("NVIDIA_MODEL_3", ""),
            "model_4": self._get_str_setting("NVIDIA_MODEL_4", ""),
            "strip_auth_header": False,
            "failover_only": False,
            "prompt_logging": True,
            "keyless": False,
        }

    def get_ollama_config(self) -> Dict[str, Any]:
        """Return OpenAI-compatible configuration for local Ollama fallback."""
        host = self._get_str_setting("OLLAMA_HOST", "http://ollama:11434").rstrip("/")
        if not host.endswith("/v1"):
            host = f"{host}/v1"
        return {
            "name": "ollama",
            "base_url": host,
            "api_key": "ollama",
            "model_1": self._get_str_setting(
                "OLLAMA_MODEL", "qwen3:4b-instruct-2507-q4_K_M"
            ),
            "model_2": "",
            "max_tokens": 300,
            "strip_auth_header": False,
            "failover_only": True,
            "prompt_logging": False,
            "keyless": False,
        }


# Global singleton instance
llm_provider_service = LLMProviderService()
