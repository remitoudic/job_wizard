# Issue #21: Write letters from matched evidence and check facts against the CV

### 1. Problem

Models received raw text and decided for themselves what matters. Nothing checked that the numbers, employers and technologies in a letter are really in the CV.

### 2. Solution proposed

**Job brief**
- One request per letter job lists the main requirements with evidence from the CV, the company's challenge, the tone and the contact person. All models share it.
- Evidence with facts that are not in the CV is removed. Requirements without evidence stay out of the prompt.
- CrewAI skips its analyst step when a brief exists.
- After an error or `JOB_BRIEF_TIMEOUT_SECONDS` (12), letters are written from the full job description and CV.
- **Off by default** (`JOB_BRIEF_ENABLED=false`), because the evaluation did not show better letters yet. It is also skipped when only the local model is available.
- A named contact person is greeted by full name, so no gender is assumed.

**Fact check**
- Numbers, about 80 well-known technologies and employer names must appear in the job description, the CV or the user's own guidance. No LLM is used.
- Single-shot models get one chance to rewrite a letter with unsupported claims.
- A letter that still has such claims loses against any letter that passes the checks.
- If no better letter exists, the user gets it with a warning that lists the claims. Showing nothing would be worse.

**Pass:** an invented number or employer is rewritten, loses, or is shown with a warning. **Fail:** it is shown without a warning, or a fact from the job description is flagged.

### 3. Implementation plan

1. Add `fact_check.py` and `job_brief.py`.
2. Create the brief in `generate_cover_letter()` and pass it to all prompts and CrewAI.
3. Check each letter, rewrite once, and add `unsupported_fact` to the quality checks.
4. Send `unverified_facts` to the page and show the warning in English, German and French.
5. Add `--brief` and `--correct-facts` to the evaluation command.

### 4. Testing strategy

#### Manual testing

1. Run the evaluation with and without `--brief --correct-facts`. Pass: better relevance and no loss of accuracy. Fail: either gets worse.
2. Generate a letter with a real model. Pass: the log shows how many requirements have evidence and how long it took.

#### Unit tests

`tests/unit/test_fact_check.py`: number formats and employers in four languages, facts from the job. `tests/unit/test_job_brief.py`: removed evidence, sharing, fallback, rewriting and the warning. `src/routes/letterSelection.test.ts`: the warning.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite. The page is covered by vitest component tests.
