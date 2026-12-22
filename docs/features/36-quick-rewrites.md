# Issue #36: Add quick rewrite actions for a letter or paragraph

### 1. Problem

Users who wanted a small change had to edit by hand or generate a completely new letter.

### 2. Solution proposed

- The result step has the buttons "Shorter" and "More formal", and "Rewrite this paragraph" below each longer paragraph.
- "Undo" goes back step by step. Edits, name changes and other versions are kept.
- `POST /api/cover-letter/rewrite` uses the active provider, then other providers, then the local model.
- The model only sees the text of the letter: no CV, name, greeting or signature. Greeting and signature stay exactly the same, and so do all other paragraphs.
- New numbers, employers or technologies are listed in the existing warning.
- A result is refused when it is in another language, not shorter, cut off, or no longer names the company. If no model returns a usable text, the letter stays unchanged and the page says so.

**Pass:** only the requested part changes, and Undo restores it. **Fail:** another paragraph, the greeting or the signature changes.

### 3. Implementation plan

1. Add `letter_rewrite.py` and the endpoint.
2. Share the signature detection with `clean_model_output()`.
3. Add the undo history to `letterVersions.ts` and the buttons to `+page.svelte`.

### 4. Testing strategy

#### Manual testing

1. Rewrite one paragraph. Pass: only this paragraph changes.
2. Click "Shorter", then "Undo". Pass: the text before returns.
3. Let the request fail. Pass: the letter is unchanged and a message appears.

#### Unit tests

`tests/unit/test_letter_rewrite.py`: splitting in four languages, refused results, fallback, new facts and route errors. `src/routes/rewrite.test.ts`: buttons, warning, undo, switching versions and errors. All models are mocked.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite. The manual steps run in a real browser with a simulated backend.
