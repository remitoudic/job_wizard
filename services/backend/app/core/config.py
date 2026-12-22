import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # LLM Settings
    OLLAMA_HOST: str = "http://ollama:11434"
    OLLAMA_MODEL: str = "qwen3:4b-instruct-2507-q4_K_M"
    OLLAMA_MAX_TOKENS: int = 800

    ENVIRONMENT: str = os.getenv(
        "ENVIRONMENT", "development"
    )  # "development" or "production"

    OPENROUTER_API_KEY: str = ""

    # Database Settings
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", "postgresql://jobwizard:jobwizard007@postgres:5432/jobwizard"
    )

    # Models Source of Truth
    OPENROUTER_MODEL: str = os.getenv(
        "OPENROUTER_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free"
    )
    OPENROUTER_MODEL_2: str = os.getenv(
        "OPENROUTER_MODEL_2", "nvidia/nemotron-3.5-lightning:free"
    )
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_MAX_TOKENS: Optional[int] = None

    # Groq Settings
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL_1: str = os.getenv("GROQ_MODEL_1", "openai/gpt-oss-120b")
    GROQ_MODEL_2: str = os.getenv("GROQ_MODEL_2", "qwen/qwen3.8-27b")
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    GROQ_MAX_TOKENS: Optional[int] = None

    # DeepSeek Settings: "deepseek-flash" is DeepSeek-V4.1-Flash (release 1214).
    # DeepSeek does not promise that API inputs are not stored or used for training,
    # so production needs an explicit opt-in.
    DEEPSEEK_API_KEY: str = ""
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    DEEPSEEK_MODEL_1: str = "deepseek-flash"
    DEEPSEEK_MODEL_2: str = ""
    DEEPSEEK_MAX_TOKENS: Optional[int] = None
    DEEPSEEK_ALLOW_IN_PRODUCTION: bool = False

    # NVIDIA NIM Settings
    NVIDIA_API_KEY: str = os.getenv("NVIDIA_API_KEY", "")
    NVIDIA_MODEL_1: str = os.getenv("NVIDIA_MODEL_1", "deepseek-ai/deepseek-v4.1-flash")
    NVIDIA_MODEL_2: str = os.getenv("NVIDIA_MODEL_2", "poolside/laguna-xs-2.1")
    NVIDIA_MODEL_3: str = os.getenv(
        "NVIDIA_MODEL_3", "nvidia/nemotron-3.5-lightning-30b-a3b"
    )
    NVIDIA_MODEL_4: str = os.getenv("NVIDIA_MODEL_4", "openai/gpt-oss-20b")

    # Tier-3 Failover Providers: Production / EU GDPR-safe zero-retention options
    AXFORGE_API_KEY: str = ""
    AXFORGE_BASE_URL: str = "https://api.axforge.ai/v1"
    AXFORGE_MODEL_1: str = "qwen3.8-27b"
    AXFORGE_MODEL_2: str = "qwen3.8-flash-next"
    AXFORGE_MAX_TOKENS: int = 2000

    CLOD_API_KEY: str = ""
    CLOD_BASE_URL: str = "https://api.clod.io/v1"
    CLOD_MODEL_1: str = "clod/gemma-4-31b-it"
    CLOD_MODEL_2: str = "clod/qwen3p5-9b"
    CLOD_MAX_TOKENS: int = 1500
    CLOD_MAX_OUTPUT_TOKENS: int = 2000

    # Tier-3 Failover Providers: Dev / personal / beta opt-in options
    OVH_ENABLED: bool = False
    OVH_API_KEY: str = ""
    OVH_BASE_URL: str = "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1"
    OVH_MODEL_1: str = "Meta-Llama-3_3-70B-Instruct"
    OVH_MODEL_2: str = "Qwen3.8-27B"
    OVH_MAX_TOKENS: int = 1800

    KILO_ENABLED: bool = False
    KILO_API_KEY: str = "anonymous"
    KILO_BASE_URL: str = "https://api.kilo.ai/api/gateway"
    KILO_MODEL_1: str = "kilo-auto/free"
    KILO_MODEL_2: str = ""
    KILO_MAX_TOKENS: int = 2000

    # Failover Chain, Token Budgets, and Privacy Gating
    LLM_FAILOVER_ORDER: str = "deepseek,groq,openrouter,axforge,clod,ovh,kilo"
    EXTRA_FAILOVER_PROVIDERS: str = ""
    LLM_DEFAULT_MAX_TOKENS: int = 1200
    LLM_REASONING_MAX_TOKENS: int = 2000
    ALLOW_PROMPT_LOGGING_PROVIDERS: bool = False
    ALLOW_KEYLESS_PROVIDERS_IN_PRODUCTION: bool = False

    # Prompt input limits in characters. Remote limits fit free tiers with
    # per-minute token quotas; local limits fit Ollama's 4,096-token context.
    PROMPT_JOB_MAX_CHARS: int = 6000
    PROMPT_CV_MAX_CHARS: int = 6000
    LOCAL_PROMPT_JOB_MAX_CHARS: int = 3000
    LOCAL_PROMPT_CV_MAX_CHARS: int = 3000

    # One request per letter job that matches the job requirements with the CV.
    # Off until an evaluation with a stronger model shows better letters.
    JOB_BRIEF_ENABLED: bool = False
    JOB_BRIEF_TIMEOUT_SECONDS: float = 12.0

    # Letter selection: collect letters during the window, then pick the best one
    LETTER_SELECTION_WINDOW_SECONDS: float = 20.0
    LETTER_JUDGE_ENABLED: bool = True
    LETTER_JUDGE_TIMEOUT_SECONDS: float = 10.0

    # LlamaCloud Settings (CV Parsing)
    LLAMA_CLOUD_API_KEY: str = ""

    # App Settings
    API_V1_STR: str = "/api"
    PROJECT_NAME: str = "Vite a Job! API"

    # Cloudinary Settings
    CLOUDINARY_URL: str = ""

    # Debugging & Logging
    DEBUG: bool = os.getenv("DEBUG", "False").lower() == "true"
    PROMPT_AUDIT_LOG_ENABLED: bool = True
    LOGS_DIR: Path = Path(os.getenv("LOGS_DIR", "./data/logs"))
    UPLOAD_DIR: Path = Path(os.getenv("UPLOAD_DIR", "./data/uploads"))
    BACKUP_DIR: Path = Path(
        os.getenv("BACKUP_DIR", "./data/backups/letters_file_backup")
    )

    # Security Settings
    SECURE_COOKIES: bool = (
        os.getenv("SECURE_COOKIES", "True").lower() == "true"
        if ENVIRONMENT == "production"
        else False
    )

    # Scraping Settings
    PROXY_FILE_PATH: str = "proxies.json"
    USE_PLAYWRIGHT: bool = True

    # Temporal Settings
    TEMPORAL_HOST: str = os.getenv("TEMPORAL_HOST", "temporal:7233")
    TEMPORAL_NAMESPACE: str = os.getenv("TEMPORAL_NAMESPACE", "jobwizard")
    TEMPORAL_RETENTION_DAYS: int = int(os.getenv("TEMPORAL_RETENTION_DAYS", "7"))

    model_config = SettingsConfigDict(
        env_file=[
            ".env",
            ".env.local",
            "../../.env",
            "../../.env.local",
        ],
        case_sensitive=True,
        extra="ignore",
    )


@lru_cache()
def get_settings():
    return Settings()


settings = get_settings()
