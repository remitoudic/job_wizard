# Issue #30: Keep edited letters when switching versions

### 1. Problem

Edits were lost when the user selected another version and came back.

- `switchVersion()` loaded the model's original text and overwrote the edited one.
- The same happened when the user changed their name, or when another version arrived in the background.

### 2. Solution proposed

- Edits stay with their version when the user switches, changes the name or receives more versions.
- Text in an open editor is saved to its version before switching.
- A name change updates every version. In edited letters only the last occurrence of the name, the signature, is replaced.
- The model's original text is still saved with the application, so the edit statistics from #19 stay correct.

**Pass:** an edit is still there after switching and after a name change. **Fail:** the original text returns, or other words change.

### 3. Implementation plan

1. Add `src/lib/letterVersions.ts` with `personalise()` and `editVersion()`.
2. Use them in `+page.svelte` for names, switching and saving.
3. Move the shared test helpers to `src/test/`.

### 4. Testing strategy

#### Manual testing

1. Edit a letter, save, select another version. Pass: the other version appears.
2. Change the first name and go back. Pass: the edit is there with the new name. Fail: the original text is shown.

#### Unit tests

`src/lib/letterVersions.test.ts`: names, edits, removed signatures and typing letter by letter. `src/routes/letterEdits.test.ts`: the steps on the page and the saved application.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite. The manual steps run in a real browser with a simulated backend.
