# Verification report: issue #37

**Show how the user's experience fits the job**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | List with evidence and a missing requirement | **Passed** | Browser check, screenshots below |
| 2 | A failed comparison does not affect the letter | **Passed** | Browser check and component test |
| 3 | Real model, English and German example | **Passed** | `qwen2.5-coder:7b`: 9 and 15 seconds. All quotes are in the CVs. "Freude an sauberer Dokumentation" was correctly shown as not found |
| 4 | Backend unit tests | **Passed** | 342 passed |
| 5 | Frontend checks | **Passed** | 0 errors, 62 tests passed |

Browser checks used the real page in Chromium with a simulated backend and invented data.

## Screenshots

**Evidence and a missing requirement**

<img src="step2.png" width="420" alt="Evidence and a missing requirement">

**After an error**

<img src="step1.png" width="420" alt="After an error">

## Notes

- The check proves that a quote is in the CV, not that it fits the requirement. In the English example, a Kafka project was shown as evidence for "5+ years with Python".
- An uploaded CV is not kept after a page refresh (#31), so the section is hidden until it is uploaded again.
- The endpoint has no login or rate limit, like the existing generation endpoint.
- Remote providers were only tested with mocks.
