# Verification report: issue #32

**Tell the user when the connection is lost**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Reconnecting message, then Retry after 30 seconds | **Passed** | Browser check, screenshots below |
| 2 | Retry shows the chosen letter, one generation request in total | **Passed** | Browser check and component test |
| 3 | Short drop recovers without an error | **Passed** | Component test |
| 4 | Backend unit tests | **Passed** | 306 passed |
| 5 | Frontend checks | **Passed** | 0 errors, 38 tests passed |

Browser checks used the real page in Chromium with a simulated backend and invented data.

## Screenshots

**After a lasting outage**

<img src="step2.png" width="420" alt="After a lasting outage">

**After Retry**

<img src="step3.png" width="420" alt="After Retry">

## Notes

- If the server is reachable but the writing process has died, the connection stays open and this message does not appear.
- The job details stay on the page. The CV and guidance are kept too, because the page is not reloaded.
