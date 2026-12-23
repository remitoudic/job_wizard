# Issue #47: Downloaded letters are still offered as unfinished

### 1. Problem

After downloading the PDF, the page still offered the letter as "unfinished" on the next visit.

**Cause:** the draft from issue #31 was saved whenever job details existed. Downloading the PDF did not delete it.

### 2. Solution proposed

- A letter is finished when its PDF was downloaded. Its draft is deleted, and the letter stays on the open page.
- Any later change to the letter or its details makes it unfinished again, because the PDF no longer matches. This includes text that is still being typed in the editor.
- The draft is kept if the download fails, or if a logged-in user's application could not be saved to the history.
- The application status ("Applied", "Finished", ...) does not change.

**Pass:** no notice after a download and refresh. **Fail:** the notice appears, or a change made after the download is lost.

### 3. Implementation plan

1. In `+page.svelte`, remember the state of the letter when the PDF is requested.
2. After a successful download, mark that state as finished.
3. Delete the draft while the current state equals the finished state. Otherwise save it.
4. Leave the list of versions and the generation marker out of the comparison, so versions that arrive in the background do not reopen a finished letter.

### 4. Testing strategy

#### Manual testing

1. Download a letter and refresh. Pass: no notice. Fail: "You have an unfinished letter" appears.
2. Download, edit the letter and refresh. Pass: the notice appears, and "Continue" shows the edit. Fail: the edit is gone.
3. Let the download fail and refresh. Pass: the notice appears. Fail: the letter is gone.

#### Unit tests

`src/routes/letterDownload.test.ts`: download, later edits, late versions, failed download and failed save to the history.

#### Integration tests

None added. The backend does not change.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite. The manual steps run in a real browser with a simulated backend.
