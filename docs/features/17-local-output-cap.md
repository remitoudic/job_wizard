# Issue #17: Apply the local output limit and reject cut-off letters

Reference: Issue #17

### 1. Problem

The issue assumed that the 300-token cap cut off local letters. **Testing showed that the cap never reached Ollama.**

- pydantic-ai sends the limit as `max_completion_tokens`. Ollama 0.40.21 ignores that field and only honours `max_tokens`. With a limit of 20, it returned 20 tokens for `max_tokens` and 111 for `max_completion_tokens`.
- On `main`, a German letter used 330 tokens despite the cap of 300. Local output was therefore unlimited.
- Nothing checked whether any model, local or remote, stopped because of a token limit. The app added a signature either way.
- The system prompt asked the local model for 150-250 words, the user prompt for 200-400.

### 2. Solution proposed

- `OLLAMA_MAX_TOKENS` (default 800) replaces the hard-coded 300 and is sent as `max_tokens`, so Ollama applies it.
- A response that stopped at the token limit counts as a failed attempt. It does not trigger provider failover.
- Only the system prompt states the length: 150-250 words for the local model, 200-400 for remote models.

**Pass:** local output stops at the limit, a cut-off letter is never returned, and complete letters fit in the default limit. **Fail:** a cut-off letter is shown with a signature.

### 3. Implementation plan

1. Add `OLLAMA_MAX_TOKENS` to `config.py` and the example environment file.
2. Send it through `extra_body` for local models in `agents.py`.
3. Check `finish_reason` in `llm_service.py`.
4. Remove the length rule from the user prompt.

### 4. Testing strategy

#### Manual testing

1. Set `OLLAMA_MAX_TOKENS=60` and generate a letter with only the local model. Pass: an error names the token limit. Fail: a partial letter is returned.
2. Use the default and generate letters in German, French and Spanish. Pass: all are complete and use fewer than 800 tokens.

#### Unit tests

`tests/unit/test_output_token_limit.py`: the setting, the field sent to Ollama, cut-off local and remote letters, and the single length rule.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: backend-only change, and this repository has no browser end-to-end suite.
