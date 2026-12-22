# Verification report: issue #36

**Add quick rewrite actions for a letter or paragraph**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | One paragraph changes, new claim is listed | **Passed** | Browser check, screenshots below |
| 2 | Undo and failed request | **Passed** | Browser check and component tests |
| 3 | Real model: English shorter, German more formal, German paragraph | **Passed** | `qwen2.5-coder:7b`: 11 to 26 seconds each. Greeting, signature and facts unchanged |
| 4 | Backend unit tests | **Passed** | 328 passed |
| 5 | Frontend checks | **Passed** | 0 errors, 57 tests passed |

Browser checks used the real page in Chromium with a simulated backend and invented data.

## Screenshots

**The new buttons**

<img src="step1.png" width="420" alt="The new buttons">

**A rewritten paragraph with a new claim**

<img src="step2.png" width="420" alt="A rewritten paragraph with a new claim">

## Notes

- The small local model shortened the letter by only 15 percent (261 to 222 words), although a third was requested. Its rewritten German paragraph also had a wrong preposition. Remote providers were only tested with mocks.
- Each click is one request to the active provider. The endpoint has no login or rate limit, like the existing generation endpoint. The text is limited to 20,000 characters.
- Rewrites count as user changes in the edit statistics from #19.
