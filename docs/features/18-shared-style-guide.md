# Issue #18: Use one style guide for all cover letter prompts

### 1. Problem

The single-shot models and CrewAI followed different, partly contradictory instructions, so quality depended on which model won.

- The system prompt asked for a signature, the user prompt forbade one.
- The only example was in English and used a phrase that the CrewAI editor bans.
- Spanish salutations and length targets differed between prompts.

### 2. Solution proposed

- `style_guide.py` defines salutation, sign-off, tone, length and banned phrases once, for English, German, French and Spanish. All prompts use it.
- Letters are 240-340 words, or 150-250 for the small local model.
- No prompt asks for a signature. The app adds the sign-off.
- Each language has its own example letter. The local model gets no example, because its context is small.
- The Spanish salutation is "Estimado equipo de selección:" everywhere.

**Pass:** each rule appears once in every prompt and no example contains a banned phrase. **Fail:** two prompts give different rules.

### 3. Implementation plan

1. Add `style_guide.py`.
2. Shorten the system prompt in `agents.py`.
3. Use the shared rules in `llm_service.py` and `crewai_workflow.py`.

### 4. Testing strategy

#### Manual testing

1. Generate an English and a German letter with the local model. Pass: right language, right salutation, one sign-off, complete ending. Fail: any of these is wrong.

#### Unit tests

`tests/unit/test_style_guide.py`, `test_prompt_context.py` and `test_output_token_limit.py`: every rule once per prompt, no signature request, and clean examples.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: backend-only change, and this repository has no browser end-to-end suite.
