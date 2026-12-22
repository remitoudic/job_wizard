# Issue #10: Add Free LLM API Failover Providers for Cover Letters and CV Parsing

Reference: Issue #10

### 1. Problem

`job_wizard` uses `pydantic_ai` (`OpenAIProvider`) with Hybrid Race Mode and provider failover (`groq` -> `openrouter`, plus `nvidia` and local `ollama`) for cover letter generation, and calls Groq directly for CV structuring. Several reliability, compatibility, and GDPR gaps exist when free-tier quotas hit `429` rate limits or transient outages:

1. **Limited failover chain (`services/backend/app/services/platform/llm_provider_service.py`)**:
   - `LLMProviderService` only models `"groq"` and `"openrouter"` with a single `_groq_rate_limit_until` cooldown. There is no configurable tier-3 failover chain (such as EU-hosted zero-retention providers `axforge` / `clod`, or opt-in keyless providers `ovh` / `kilo`, or custom `EXTRA_FAILOVER_PROVIDERS`).
   - `LLMService` in `services/backend/app/services/cover_letter/llm_service.py` hardcodes `max_retries = 1` and only calls `report_rate_limit()` for `"groq"` and `"openrouter"`.
2. **No failover in CV structuring (`services/backend/app/services/cv_refresh/cv_parsers/cv_parser_service.py`)**:
   - `CVParserService._structure_with_llm()` hardcodes `https://api.groq.com/openai/v1` and `settings.GROQ_MODEL_1`. When Groq returns `429` or fails, CV parsing immediately degrades to `CVData(summary=cv_markdown[:500])` instead of failing over to secondary providers or local Ollama.
3. **Anonymous endpoints fail (`services/backend/app/services/platform/agents.py`)**:
   - `create_custom_openai_provider()` always passes an `api_key`, causing `AsyncOpenAI` / `OpenAIProvider` to send an `Authorization: Bearer ...` header. OVHcloud's anonymous AI Endpoints tier (`https://oai.endpoints.kepler.ai.cloud.ovh.net/v1`) rejects any request containing an `Authorization` header.
4. **Reasoning models can return empty cover letters (`services/backend/app/services/platform/agents.py` & `llm_service.py`)**:
   - `create_writing_agent()` fixes `max_tokens: 500` for remote providers (except `nvidia`, where it omits `max_tokens`). Reasoning-capable models (e.g., `kilo-auto/free`, `Qwen3.8-27B`, `openai/gpt-oss-120b`) can consume the entire 500-token budget on internal reasoning tokens and return empty content, which `LLMService` would accept and sign with a signature only.
5. **Quota exhaustion & GDPR exposure (`services/backend/app/services/cover_letter/llm_service.py` & `config.py`)**:
   - Hybrid Race Mode launches up to 5 concurrent requests per cover letter. Additional free/keyless providers must act as **failover-only** (single-model retry when earlier tiers fail) rather than always-on racers so IP/daily quotas are not burned unnecessarily.
   - CVs and cover letters contain PII (name, email, phone, address, work history). Prompt-logging or trial-only free tiers (`kilo`, OpenRouter `:free`, NVIDIA free) and unauthenticated keyless production routes must be gated off by default when `ENVIRONMENT=production`.

### 2. Solution proposed

1. **Configurable Tier-3 Failover Providers (`config.py` + `LLMProviderService`)**:
   - Add typed settings for EU GDPR-safe zero-retention tier-3 providers (`AXFORGE_*`, `CLOD_*`), opt-in keyless/dev providers (`OVH_*`, `KILO_*`), `LLM_FAILOVER_ORDER`, `EXTRA_FAILOVER_PROVIDERS`, `LLM_DEFAULT_MAX_TOKENS`, `LLM_REASONING_MAX_TOKENS`, `ALLOW_PROMPT_LOGGING_PROVIDERS`, and `ALLOW_KEYLESS_PROVIDERS_IN_PRODUCTION`.
   - Refactor `LLMProviderService` to maintain a per-provider cooldown dictionary (`_rate_limit_until`), build an ordered failover chain via `get_failover_chain()` / `get_available_providers()`, expose `get_ollama_config()`, and provide `classify_provider_error()`.
   - When `ENVIRONMENT=production`, exclude `kilo`, OpenRouter `:free` models, NVIDIA free (`get_nvidia_config()`), and keyless `ovh` by default unless explicitly opted in via `ALLOW_PROMPT_LOGGING_PROVIDERS` / `ALLOW_KEYLESS_PROVIDERS_IN_PRODUCTION`. Zero-retention providers (`axforge`, `clod`) and key-authenticated `ovh` (`OVH_API_KEY` set) remain eligible in production when configured.
2. **Anonymous Endpoint Support (`agents.py`)**:
   - Update `create_custom_openai_provider(base_url, api_key=None, strip_auth_header=False)` so that when `strip_auth_header=True` or `api_key` is empty/whitespace, an `httpx` request hook (`strip_auth_header_hook`) removes any `Authorization` header before transmission.
3. **Reasoning-Safe Token Limits & Empty-Output Guard (`agents.py` + `llm_service.py`)**:
   - Add `is_reasoning_model()` and `resolve_max_tokens()` in `agents.py` so reasoning-capable models receive `>= 1500` `max_tokens` (default `LLM_REASONING_MAX_TOKENS=2000`, capped by provider `max_output_tokens` such as CLōD's `2000`), non-reasoning remote models keep `LLM_DEFAULT_MAX_TOKENS=1200`, local Ollama keeps `300`, and NVIDIA omits `max_tokens`.
   - Reject empty/whitespace post-cleaned outputs in `LLMService.generate_cover_letter()` so a reasoning model that hits its token budget cannot win the race with an empty body.
4. **Failover-Only Discipline for Tier-3 Providers (`llm_service.py`)**:
   - Keep Hybrid Race Mode for primary `groq` / `openrouter` (+ `nvidia` when enabled).
   - Providers marked `failover_only=True` (tier-3 providers `axforge`, `clod`, `ovh`, `kilo`, and custom extras) are never raced on attempt 1 and run only a single `model_1` request without spawning `model_2` or `nvidia` when failed over to.
   - Dynamically retry across the full failover chain (up to `len(chain) - 1` retries) and report rate-limit/server/auth errors for any active provider.
5. **Failover in CV Structuring (`cv_parser_service.py`)**:
   - Route `CVParserService._structure_with_llm()` through `llm_provider_service.get_available_providers()` followed by `llm_provider_service.get_ollama_config()`, reporting `429`/server/auth errors via `report_rate_limit()` and only returning `CVData(summary=cv_markdown[:500])` if every configured provider and local Ollama fail.

#### Validation Criteria (Pass / Fail)

1. **Multi-tier failover chain & cooldown**: Given `groq`, `openrouter`, `axforge`, `clod`, `ovh`, and `kilo` configured, `report_rate_limit()` advances `get_active_provider()` through the chain in `LLM_FAILOVER_ORDER` and restores `groq` once its cooldown expires. **Pass:** exact chain progression and cooldown recovery; **Fail:** stuck on `openrouter` or wrong order.
2. **Production GDPR gating**: When `ENVIRONMENT=production` with default privacy flags, `kilo`, keyless `ovh`, OpenRouter `:free`, and NVIDIA free are excluded, while `axforge`, `clod`, and keyed `ovh` remain available. **Pass:** prompt-logging/keyless providers omitted; **Fail:** any prompt-logging or keyless provider active by default in production.
3. **Anonymous `Authorization` header stripping**: Calling `create_custom_openai_provider(base_url, api_key="", strip_auth_header=True)` sends zero `Authorization` header over HTTP even if `OPENAI_API_KEY` is in `os.environ`. **Pass:** wire request has no `authorization` header; **Fail:** `Authorization: Bearer ...` header is sent.
4. **Reasoning-safe token budgets & empty-output rejection**: Reasoning models (`kilo-auto/free`, `Qwen3.8-27B`, `openai/gpt-oss-120b`) receive `max_tokens >= 1500` in `model_settings` and HTTP payloads, and empty model output raises an error instead of returning a signature-only cover letter. **Pass:** `max_tokens >= 1500` and empty output fails over; **Fail:** `max_tokens` below 1500 or empty cover letter returned.
5. **Failover-only tier-3 behavior**: Primary race does not invoke tier-3 providers; on `429`, `LLMService` fails over to the next provider using only `model_1`. **Pass:** single `model_1` failover request only after primary fails; **Fail:** tier-3 invoked during primary race or spawns concurrent racers.
6. **CV parser failover & Ollama fallback**: On Groq `429`, `CVParserService._structure_with_llm()` calls `report_rate_limit("groq")` and returns valid `CVData` from the next provider or local Ollama. **Pass:** structured `CVData` returned; **Fail:** immediate fallback to `cv_markdown[:500]` while healthy providers or Ollama are available.

### 3. Implementation plan

1. Update `services/backend/app/core/config.py` with tier-3 provider, failover ordering, token budget, and production privacy gating settings.
2. Refactor `services/backend/app/services/platform/llm_provider_service.py` to support per-provider rate-limit tracking, `get_failover_chain()`, `get_available_providers()`, `get_ollama_config()`, `classify_provider_error()`, `EXTRA_FAILOVER_PROVIDERS`, and `ENVIRONMENT=production` gating.
3. Update `services/backend/app/services/platform/agents.py` to add `strip_auth_header_hook`, anonymous mode in `create_custom_openai_provider()`, `is_reasoning_model()`, and `resolve_max_tokens()` in `create_writing_agent()`.
4. Update `services/backend/app/services/cover_letter/llm_service.py` to support multi-tier `failover_only` retries, anonymous provider eligibility (`strip_auth_header`), generic `report_rate_limit()` reporting, and empty-output rejection.
5. Refactor `services/backend/app/services/cv_refresh/cv_parsers/cv_parser_service.py` (`_structure_with_llm()`) to iterate through `llm_provider_service.get_available_providers()` + local Ollama with `report_rate_limit()` handling.
6. Add comprehensive unit tests in `services/backend/tests/unit/test_free_llm_failover.py` and run all backend unit tests and linters (`ruff`, `prettier`).

```mermaid
flowchart TD
    Req["LLM Request (Cover Letter or CV Parsing)"] --> EnvCheck{"ENVIRONMENT == production?"}
    EnvCheck -- "Yes (default flags)" --> ProdChain["Eligible Chain: groq -> paid openrouter -> axforge -> clod -> keyed ovh"]
    EnvCheck -- "No (dev/beta)" --> DevChain["Eligible Chain: groq -> openrouter -> axforge -> clod -> ovh -> kilo"]
    ProdChain --> TryNext["Try next non-rate-limited provider"]
    DevChain --> TryNext
    TryNext --> AuthCheck{"Anonymous / strip_auth_header?"}
    AuthCheck -- "Yes" --> StripAuth["httpx hook removes Authorization header"]
    AuthCheck -- "No" --> BearerAuth["Send Authorization Bearer key"]
    StripAuth --> TokenBudget["resolve_max_tokens: >=1500 reasoning / 1200 standard"]
    BearerAuth --> TokenBudget
    TokenBudget --> CallLLM["Call OpenAI-compatible endpoint"]
    CallLLM -- "200 + non-empty valid output" --> Success["Return Cover Letter / CVData"]
    CallLLM -- "429 / 5xx / 401 / empty output" --> ReportRL["report_rate_limit(provider)"]
    ReportRL --> MoreRemote{"More remote providers?"}
    MoreRemote -- "Yes" --> TryNext
    MoreRemote -- "No (CV Parsing)" --> OllamaFallback["Fallback to local Ollama"]
    OllamaFallback -- "Valid CVData" --> Success
    OllamaFallback -- "All failed" --> RawFallback["Return CVData(summary=cv_markdown[:500])"]
```

**Open choices:** None.

### 4. Testing strategy

#### Manual testing

1. **Anonymous `Authorization` header stripping:** Point an `ovh` anonymous provider (`OVH_ENABLED=True`, `OVH_API_KEY=""`) at a local mock HTTP server that rejects requests containing `Authorization` with HTTP `401`.
   - _Pass:_ Request succeeds (`200`) and captured headers contain no `authorization` key.
   - _Fail:_ Server receives `Authorization: Bearer ...` and returns `401`.
2. **Multi-tier cover letter failover:** Configure `groq`, `axforge`, and `ovh` against local mock endpoints where `groq` and `axforge` return HTTP `429` and `ovh` returns `200`.
   - _Pass:_ Attempt 1 races only primary (`groq`) + local; after `429`, retries cleanly on `axforge` (`429`) then `ovh` (`200`) using `model_1` only, returning the cover letter.
   - _Fail:_ Tier-3 providers are called on attempt 1 or failover exhausts retries early.
3. **Reasoning-model `max_tokens` and empty-output rejection:** Call `create_writing_agent()` and `LLMService.generate_cover_letter()` with a reasoning model (`kilo-auto/free` / `Qwen3.8-27B`) against the local HTTP server.
   - _Pass:_ Wire JSON payload has `max_tokens >= 1500`; if the server returns whitespace/empty content, the attempt fails over instead of returning a blank signature-only letter.
   - _Fail:_ Payload has `max_tokens` < 1500 or empty cover letter body is returned.
4. **CV parser failover on `429` to tier-3 and Ollama:** Run `CVParserService._structure_with_llm()` when `groq` returns HTTP `429` and `axforge` (or local `ollama`) returns valid CV JSON.
   - _Pass:_ `report_rate_limit("groq")` is recorded and structured `CVData` is returned.
   - _Fail:_ `CVData(summary=cv_markdown[:500])` is returned without trying failover providers or Ollama.
5. **Production privacy gating (`ENVIRONMENT=production`):** Evaluate `LLMProviderService.get_failover_chain()` and `get_nvidia_config()` under `ENVIRONMENT=production` with default flags vs explicit opt-in flags.
   - _Pass:_ `kilo`, keyless `ovh`, OpenRouter `:free`, and NVIDIA free are excluded by default; `axforge`, `clod`, and keyed `ovh` remain active.
   - _Fail:_ Any prompt-logging or keyless provider appears in the default production chain.
6. **Automated test suite & lint gate:** Run `uv run pytest tests/unit/ -v` and `ruff check` / `ruff format --check`.
   - _Pass:_ All unit tests pass (`0` failed) and `ruff` reports `0` issues.
   - _Fail:_ Any test or lint error.

#### Unit tests

- New suite: `services/backend/tests/unit/test_free_llm_failover.py` covering:
  - Failover chain ordering (`LLM_FAILOVER_ORDER`), cooldown expiration, and `EXTRA_FAILOVER_PROVIDERS`.
  - `ENVIRONMENT=production` GDPR/privacy gating for `kilo`, `ovh` (keyless vs keyed), OpenRouter `:free` vs paid, NVIDIA, `axforge`, and `clod`.
  - `create_custom_openai_provider()` `Authorization` header stripping with `httpx.MockTransport` (including when `OPENAI_API_KEY` is present in `os.environ`).
  - `is_reasoning_model()`, `resolve_max_tokens()`, and empty-output rejection in `LLMService`.
  - `failover_only` single-model retry discipline in `LLMService.generate_cover_letter()`.
  - `CVParserService._structure_with_llm()` failover on `429`, Ollama fallback, and final markdown summary fallback when all providers fail.
- Existing suites to rerun: all files in `services/backend/tests/unit/` (including `test_config.py`, `test_groq_unit.py`, `test_nvidia_integration.py`, `test_llm_race_logic.py`).

#### Integration tests

- Wire-level local `http.server` / `uvicorn`-style HTTP verification via `services/backend/.venv/bin/python` confirming real TCP/HTTP serialization of headers (`Authorization` omitted), JSON request bodies (`max_tokens`), HTTP `429` handling, and `CVParserService` failover.

#### End-to-end tests

- `Not applicable: backend-only LLM provider failover change with no frontend or UI changes.`
