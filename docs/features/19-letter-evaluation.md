# Issue #19: Add a repeatable quality evaluation for cover letters

### 1. Problem

Nothing showed whether a prompt or model change improves letters. `tests/unit/test_quality.py` only prints two outputs for a person to compare.

The saved letters could not be compared with the user's final version either: the page stored fixed model names (`gpt-4o`, `llama-3.2-1b`) and the already edited text.

### 2. Solution proposed

- `evaluation/cases.json`: 20 invented job and CV pairs, 5 per language.
- `quality_checks.py`: language, length, company name, placeholders, banned phrases and complete ending. No LLM needed.
- `letter_judge.py`: scores relevance, evidence, accuracy and tone from 1 to 5. Only runs with `--judge`.
- `python -m app.benchmarks.evaluate_letters` reports results per model and language and compares them with a saved report.
- `python -m app.benchmarks.user_edits` shows how much of each model's letters users keep. It prints counts only.
- The page now saves the real model name and the original text. Older records are ignored, because they cannot be paired reliably.

**Pass:** one command produces scores per model and language, and CI never calls an LLM. **Fail:** a report contains letter or CV text.

### 3. Implementation plan

1. Move the prompt building to `letter_prompt.py`, so the evaluation uses the real prompts.
2. Add the checks, the judge and the cases.
3. Add both commands and document them in `docs/DEVELOPMENT.md`.
4. Save the real model name and original text in `+page.svelte`.
5. Record a baseline with the local model.

### 4. Testing strategy

#### Manual testing

1. Run the command with `--judge --save`. Pass: a table with results per language, and a report file without letter text. Fail: missing scores or any letter text.

#### Unit tests

`tests/unit/test_quality_checks.py` and `tests/unit/test_letter_evaluation.py`: every check in four languages, judge order and errors, reports and pairing. All models are mocked.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite. The page is covered by vitest component tests.
