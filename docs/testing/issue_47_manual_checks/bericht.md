# Verification report: issue #47

**Downloaded letters are still offered as unfinished**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Download, then refresh: no unfinished letter is offered | **Passed** | Browser check and component test |
| 2 | Download, edit, then refresh: the edited letter is offered and restored | **Passed** | Browser check and component test |
| 3 | Failed download: the draft is kept | **Passed** | Browser check and component test |
| 4 | Failed save to the history (logged in): the draft is kept | **Passed** | Component test |
| 5 | A version that arrives after the download does not reopen the letter | **Passed** | Component test |
| 6 | Frontend checks | **Passed** | 0 errors, 68 tests passed, build passed |

Browser checks used the real page in Chromium, logged out, with a simulated backend and invented data. Without the fix, 4 of the 6 new tests fail.

## Screenshots

**The letter was downloaded**

<img src="step1.png" width="420" alt="The letter was downloaded">

**After a refresh, nothing is offered**

<img src="step2.png" width="420" alt="After a refresh, nothing is offered">

**After a download and an edit, the letter is offered**

<img src="step3.png" width="420" alt="After a download and an edit, the letter is offered">

**The restored letter with its edit**

<img src="step4.png" width="420" alt="The restored letter with its edit">

**After a failed download, the letter is offered**

<img src="step5.png" width="420" alt="After a failed download, the letter is offered">

## Notes

- Opening the editor or changing the header after a download counts as a change, so the letter is offered again.
- People who are not logged in have no history. After a download and refresh, they only have the PDF.
- The application status code was not changed.
