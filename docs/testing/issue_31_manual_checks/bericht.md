# Verification report: issue #31

**Protect letters from "Start Over" and page refresh**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Draft offered after a refresh, edit restored | **Passed** | Browser check, screenshots below |
| 2 | "Start Over" asks first, and Cancel keeps the letter | **Passed** | Browser check and component test |
| 3 | Letter and draft are gone after logout | **Passed** | Browser check and component test |
| 4 | Draft is not offered to another account | **Passed** | Component test |
| 5 | Frontend checks | **Passed** | 0 errors, 34 tests passed |

Browser checks used the real page in Chromium with a simulated backend and invented data.

## Screenshots

**The draft is offered**

<img src="step1.png" width="420" alt="The draft is offered">

**The restored letter with its edit**

<img src="step2.png" width="420" alt="The restored letter with its edit">

## Notes

- An uploaded CV and photo must be uploaded again after a refresh. A CV saved in the profile is loaded as usual.
- After a refresh, versions that were still being written are not added to the draft.
- People who share a computer without logging in can see each other's drafts for up to 24 hours. "Start Over" deletes them.
