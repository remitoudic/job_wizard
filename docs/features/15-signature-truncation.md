# Issue #15: Remove signatures without cutting letters

Reference: Issue #15

### 1. Problem

`LLMService.clean_model_output()` searched for sign-off words anywhere and deleted everything after the first match. A sentence such as "I sincerely believe this fits your roadmap." removed the rest of the letter.

### 2. Solution proposed

- A signature is removed only when a sign-off phrase starts its own line, is followed by nothing but a name, and is within the last 8 non-empty lines.
- More variants are recognised, such as "Yours faithfully", "Bien cordialement" and "Veuillez agréer".
- French closing sentences starting with "Je vous prie d'agréer" on their own line are still removed, because the app adds its own sign-off. Inside a sentence they are kept.

**Pass:** sign-off words inside the text change nothing, and real signatures in four languages are removed. **Fail:** any body text is lost, or a model signature remains above the one the app adds.

### 3. Implementation plan

1. Replace the search pattern with line-based patterns in `llm_service.py`.
2. Look only at the last lines of the letter.
3. Add regression tests.

### 4. Testing strategy

#### Manual testing

1. Clean a letter that contains "I sincerely believe" and ends with "Kind regards, Jane Smith". Pass: only the signature is gone. Fail: body text is missing.

#### Unit tests

`tests/unit/test_signature_stripping.py`: 8 sentences that must be kept, 14 signatures that must be removed, and repeated cleaning.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: backend-only change, and this repository has no browser end-to-end suite.
