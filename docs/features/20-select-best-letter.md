# Issue #20: Select the best cover letter instead of the first one

### 1. Problem

The first model to respond became the primary letter, so speed decided and not quality. The page then switched to CrewAI, NVIDIA, Mistral or Qwen letters by name as soon as one arrived, whatever its quality.

### 2. Solution proposed

- Letters are collected for `LETTER_SELECTION_WINDOW_SECONDS` (20). The window ends early once every model has finished.
- A letter that fails a check never beats one that passes. The LLM judge from #19 ranks the letters that pass.
- If the judge fails or needs more than `LETTER_JUDGE_TIMEOUT_SECONDS` (10), the first letter that passed wins. `LETTER_JUDGE_ENABLED=false` turns it off.
- If the window closes without a usable letter, the first usable one is taken. Style and length problems count as usable, so they do not extend the wait. The limit stays 60 seconds.
- Later letters become alternatives, as before.
- The log shows checks, scores and the reason, without letter or CV text.
- The page keeps the backend's choice and shows the other letters in the version list. It says when letters are being compared, and "Recommended" marks the chosen letter instead of every CrewAI letter.

**Pass:** a slower, better letter becomes primary. **Fail:** a letter with a problem is primary while a valid one is available.

### 3. Implementation plan

1. Add `letter_selection.py`.
2. Collect candidates in the race loop of `llm_service.py`.
3. Add the three settings.
4. Remove the automatic switching from `+page.svelte`, and add the primary letter before its alternatives.

### 4. Testing strategy

#### Manual testing

1. Generate a letter with two real models and the judge. Pass: the log names the winner, the scores and the reason. Fail: the first letter wins without a comparison.

#### Unit tests

`tests/unit/test_letter_selection.py`: ranking, judge errors and timeout, window, late letters and logs. `src/routes/letterSelection.test.ts`: later letters do not replace the primary one.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite. The page is covered by vitest component tests.
