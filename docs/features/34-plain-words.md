# Issue #34: Replace AI jargon with words job seekers understand

### 1. Problem

The page used internal terms such as "AI Engine Progression", "generation race", "Active Model" and "Groq (model name) (Winner)". They mean little to applicants.

### 2. Solution proposed

- The progress list is called "Writing your letter", and its steps describe what happens in plain words.
- Versions are called "Best match", "Version 2", "Version 3" and so on. New versions are added at the end, so names stay the same.
- The model name is shown as a small detail only, and is still saved with the application for the evaluation from #19.
- The "Recommended" badge is gone, because "Best match" already says it.
- All wording is available in English, German and French.

**Pass:** none of the old terms is visible, and names stay the same when more letters arrive. **Fail:** a model name is used as a version name.

### 3. Implementation plan

1. Change the texts in `en.json`, `de.json` and `fr.json`.
2. Add stable version names to `+page.svelte`.

### 4. Testing strategy

#### Manual testing

1. Start a letter and watch the progress. Pass: plain words only.
2. Open the version list. Pass: "Best match, Version 2, Version 3".

#### Unit tests

`src/routes/letterSelection.test.ts`: version names, their order when more letters arrive, and no old terms.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite. The manual steps run in a real browser with a simulated backend.
