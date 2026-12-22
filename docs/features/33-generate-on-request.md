# Issue #33: Start generation only when the user asks for it

### 1. Problem

With a job URL, "Next Step" already started the letter, although the next page says "Verify the details before generating your letter." The page then jumped to the result while the user was still reviewing. A changed job description needed a second generation. Changes to the job title and company were ignored.

Correction to the issue: manual input did not start early, only the job URL and "Update & Regenerate" did.

### 2. Solution proposed

- The letter is only written after a click on "Generate Cover Letter".
- Title, company and description from the review step are used for the first letter.
- The review fields are locked while the letter is being written.
- When the letter is ready, the page only moves on if the user is still on the review step.
- A letter for one job is no longer shown after the user enters another job.

The issue also described an alternative: keep the early start and explain it better. This was not chosen, because it uses provider quota for letters that the user may change right away.

**Pass:** no request before the click, and the changed details are in the request. **Fail:** a letter starts by itself.

### 3. Implementation plan

1. Remove the automatic start from `handleParseJob()` and `handleProceedDuplicate()` in `+page.svelte`.
2. Send the edited title and company.
3. Add `clearLetter()` and use it when the job changes.

### 4. Testing strategy

#### Manual testing

1. Enter a job URL and open the review step. Pass: nothing is written yet.
2. Change the title and click "Generate Cover Letter". Pass: one request with the new title.

#### Unit tests

`src/routes/generateOnRequest.test.ts`: URL and manual input, changed details, locked fields, staying on the first step and changing the job.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite. The manual steps run in a real browser with a simulated backend.
