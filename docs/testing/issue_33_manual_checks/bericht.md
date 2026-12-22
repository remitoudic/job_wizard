# Verification report: issue #33

**Start generation only when the user asks for it**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | No letter is written before the click | **Passed** | Browser check, screenshots below |
| 2 | The first letter uses the changed job title | **Passed** | Browser check and component test |
| 3 | Manual input, locked fields, changing the job | **Passed** | Component tests |
| 4 | Frontend checks | **Passed** | 0 errors, 43 tests passed |

Browser checks used the real page in Chromium with a simulated backend and invented data.

## Screenshots

**Review step**

<img src="step1.png" width="420" alt="Review step">

**The letter after the click**

<img src="step2.png" width="420" alt="The letter after the click">

## Notes

- **Trade-off:** users now wait for the letter after their click. Before, part of that time passed during the review.
