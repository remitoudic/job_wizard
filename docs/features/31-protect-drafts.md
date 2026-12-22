# Issue #31: Protect letters from "Start Over" and page refresh

### 1. Problem

One click on "Start Over", a refresh or a closed tab deleted the letter and everything the user had entered. Nothing was saved before the PDF was created.

### 2. Solution proposed

- "Start Over" asks for confirmation when a letter exists.
- The unfinished letter is saved in the browser. After a refresh, the page offers to continue or delete it. All versions, edits, job details and header fields come back.
- **Privacy:** a draft is only offered to the account that created it. It is deleted on logout, on "Start Over", on request, and when the page is opened after more than 24 hours. The CV text and photo are not stored.
- Logout also clears the letter from the open page. Before, it stayed visible.

**Pass:** a refresh loses no text, and nothing is left after logout. **Fail:** an edit is lost, or another account sees the draft.

### 3. Implementation plan

1. Add `src/lib/draft.ts` with owner and expiry.
2. Save and restore drafts in `+page.svelte`, and add the notice in English, German and French.
3. Close the event connection on "Start Over", so late letters do not bring the old one back.
4. Use Svelte's browser build in `vitest.config.ts`. Before, `onMount` never ran in component tests.

### 4. Testing strategy

#### Manual testing

1. Edit a letter and refresh. Pass: the page offers the draft, and "Continue" shows the edit.
2. Click "Start Over" and cancel. Pass: the letter stays.
3. Log out. Pass: the letter and the stored draft are gone.

#### Unit tests

`src/lib/draft.test.ts`: owner, expiry and broken data. `src/routes/letterDraft.test.ts`: restoring, deleting, confirmation, logout and a second account.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite. The manual steps run in a real browser with a simulated backend.
