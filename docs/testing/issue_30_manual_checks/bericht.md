# Verification report: issue #30

**Keep edited letters when switching versions**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Edit, switch version, change the name, switch back | **Passed** | Browser check, screenshots below |
| 2 | Text in an open editor survives switching | **Passed** | Component test |
| 3 | The original text is saved with the application | **Passed** | Component test |
| 4 | Frontend checks | **Passed** | 0 errors, 25 tests passed |

Browser checks used the real page in Chromium with a simulated backend and invented data.

## Screenshots

**The edited version**

<img src="step1.png" width="420" alt="The edited version">

**Back on the edited version, with the new name**

<img src="step3.png" width="420" alt="Back on the edited version, with the new name">

## Notes

- If the user edits the name inside the letter by hand, later changes in the name field no longer update that letter.
