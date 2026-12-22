# Issue #37: Show how the user's experience fits the job

### 1. Problem

Users could not see how their experience matches the job, or which requirements their CV does not cover.

### 2. Solution proposed

- The result step has a new section "How your experience fits the job". A click on "Compare" lists the main requirements with a quote from the CV, or "Not found in your CV".
- The comparison is only made on request, with one request to the active provider and the local model as fallback. It uses the job brief from #21 for this list only: `JOB_BRIEF_ENABLED` stays off, and the letters do not change.
- Evidence must pass the fact check, and at least 80 percent of its words must be in the CV. Otherwise the requirement is shown without evidence.
- Without a CV the section is hidden. After an error, a short message appears and the letter is not affected.
- Contact details from a stored CV are not sent.

**Pass:** each quote is in the CV, and unproven requirements are worded neutrally. **Fail:** invented evidence is shown.

### 3. Implementation plan

1. Add `job_match.py` and `POST /api/job-match`.
2. Move the reading of stored CVs from the route to `stored_cv.py`, so both endpoints use it.
3. Ask for evidence in the words of the CV in `job_brief.py`.
4. Add `JobMatch.svelte` with English, German and French texts.

### 4. Testing strategy

#### Manual testing

1. Click "Compare" on a finished letter. Pass: requirements with quotes, and a missing one marked neutrally.
2. Let the request fail. Pass: a message appears and the letter stays.

#### Unit tests

`tests/unit/test_job_match.py`: quotes, fallback, errors, stored and uploaded CVs. `src/routes/jobMatch.test.ts`: list, error and no CV. All models are mocked.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite. The manual steps run in a real browser with a simulated backend.
