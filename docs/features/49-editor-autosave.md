# Issue #49: Unsaved edits are missing from the PDF and lost after download

### 1. Problem

Downloading the PDF while the editor was open used the old text. Since issue #47 the draft was deleted as well, so a refresh lost the changes.

**Cause:** the editor kept its own copy of the text, which only reached the letter through "Save Changes".

### 2. Solution proposed

- The editor writes into the letter while the user types. There is no unsaved text any more.
- Downloading closes the editor. The PDF and the history contain the new text, and the letter counts as finished.
- A change after a download removes the old PDF, so the next download creates a new one. This also applies to changes made while a PDF is being created.
- Opening the editor without a change keeps the letter finished.
- "Done" closes the editor. "Undo changes" restores the text from when the editor was opened. They replace "Save Changes" and "Discard".
- The user can clear the text and start again. An empty letter cannot be downloaded, and closing the editor brings the earlier text back.

**Pass:** the PDF always contains the text on the page, and a refresh loses nothing. **Fail:** a PDF contains old text, or typed text is lost.

### 3. Implementation plan

1. In `+page.svelte`, replace `tempCoverLetter` with direct updates of the letter and its version.
2. Remember the version when the editor opens, for "Undo changes".
3. Leave the editor state out of the draft, so opening the editor is not a change.
4. Close the editor when a PDF is created or a new letter is generated.
5. Add the new texts in English, German and French.

### 4. Testing strategy

#### Manual testing

1. Edit the letter and click "Download as PDF" with the editor open, then refresh. Pass: the PDF request contains the new text, and no unfinished letter is offered. Fail: old text, or a notice.
2. Edit the letter and refresh without clicking a button. Pass: "Continue" shows the edit. Fail: the edit is gone.
3. Edit after a download and download again. Pass: a new PDF with the new text. Fail: the old PDF.
4. Click "Undo changes". Pass: the text from before is back. Fail: the edit stays.

#### Unit tests

`src/routes/letterAutosave.test.ts`: the cases above, opening without a change, an empty text, and a change while the PDF is being created. `letterEdits.test.ts`, `letterDraft.test.ts` and `connection.test.ts` use the new buttons.

#### Integration tests

None added. The backend does not change.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite. The manual steps run in a real browser with a simulated backend.
