# Verification report: issue #49

**Unsaved edits are missing from the PDF and lost after download**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Download with the editor open: new text in the PDF request, letter finished | **Passed** | Browser check and component test |
| 2 | The history gets the new text (logged in) | **Passed** | Component test |
| 3 | Typed text is kept after a refresh without clicking a button | **Passed** | Browser check and component test |
| 4 | A change after a download leads to a new PDF | **Passed** | Browser check and component test |
| 5 | A change while the PDF is being created is not marked as finished | **Passed** | Component test |
| 6 | Opening the editor without a change keeps the letter finished | **Passed** | Component test |
| 7 | "Undo changes" restores the earlier text | **Passed** | Browser check and component test |
| 8 | Clearing the text keeps the editor open, and an empty letter is never kept | **Passed** | Component test |
| 9 | Frontend checks | **Passed** | 0 errors, 76 tests passed, build passed |

Browser checks used the real page in Chromium, logged out, with a simulated backend and invented data. They checked the text sent to the PDF service, not a rendered PDF.

## Screenshots

**The editor saves automatically**

<img src="step1.png" width="420" alt="The editor saves automatically">

**After downloading with the editor open, the new text is in the letter**

<img src="step2.png" width="420" alt="After downloading with the editor open, the new text is in the letter">

**After a refresh, the downloaded letter is not offered as unfinished**

<img src="step3.png" width="420" alt="After a refresh, the downloaded letter is not offered as unfinished">

**Text typed without clicking a button is restored after a refresh**

<img src="step4.png" width="420" alt="Text typed without clicking a button is restored after a refresh">

**The text after "Undo changes"**

<img src="step5.png" width="420" alt="The text after Undo changes">

## Notes

- "Undo changes" works until the editor is closed or the page is refreshed.
- If a draft was saved by the previous release with unsaved text in an open editor, only its last saved text is restored. Drafts expire after 24 hours.
