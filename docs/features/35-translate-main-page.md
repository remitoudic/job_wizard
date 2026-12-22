# Issue #35: Translate all remaining texts on the main page

### 1. Problem

About 80 texts were written directly in the page, so German and French users saw a mix of languages: buttons, form labels, the duplicate warning, tooltips and error messages.

### 2. Solution proposed

- All texts of the main page, the CV panel, the menu and the footer come from `en.json`, `de.json` and `fr.json`.
- Dates in the duplicate warning use the selected language.
- Format names ("DIN 5008") and placeholders inside the letter stay as they are, because they follow the language of the letter.
- New tests find texts without a translation, unknown keys and missing keys, so the page stays complete.

**Pass:** no English text in German or French, except names and the user's own content. **Fail:** any other English text.

### 3. Implementation plan

1. Add `src/lib/i18n/untranslated.ts`, which lists fixed texts in a component.
2. Move all texts it finds to the translation files.
3. Keep the check as a test.

### 4. Testing strategy

#### Manual testing

1. Log in as a user with German as language and go through all three steps. Pass: labels, buttons, menu and footer are German.

#### Unit tests

`src/lib/i18n/translations.test.ts`: same keys in all languages, no empty texts, no fixed texts and no unknown keys in four components.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite. The manual steps run in a real browser with a simulated backend.
