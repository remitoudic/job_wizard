# Verification report: issue #35

**Translate all remaining texts on the main page**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | All three steps in German | **Passed** | Browser check, screenshots below |
| 2 | No fixed texts, English, German and French have the same keys | **Passed** | Unit tests |
| 3 | German and French reviewed by fluent speakers | **Open** | Needs a person, see notes |
| 4 | Frontend checks | **Passed** | 0 errors, 54 tests passed |

Browser checks used the real page in Chromium with a simulated backend and invented data.

## Screenshots

**Step 1 in German**

<img src="step1.png" width="420" alt="Step 1 in German">

**Step 3 in German**

<img src="step3.png" width="420" alt="Step 3 in German">

## Notes

- **Still open:** the German and French texts were written for this change and need a review by fluent speakers.
- Detailed error messages from the server are still in English. Only the general messages are translated.
- Other pages, such as profile and applications, were not part of this issue.
