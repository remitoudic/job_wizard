# Verification report: issue #51

**Admin page loads slowly because the user list waits for all health checks**

| Check | Before | After |
| --- | --- | --- |
| Users visible when the health checks take 8 s | 8.9 s | **0.8 s** |
| Login check takes 0.9 s | Admin is sent to the start page | **Admin page opens** |
| Health report when each service takes 0.2 s | 1.5 s | **under 0.8 s** |
| JavaScript and CSS of the admin page | 291 KB | **about 82 KB** |

The page was measured in Chromium with a simulated backend and invented data. The size was calculated from the files in production, compressed with gzip. The new nginx configuration was tested in a real nginx container: scripts and styles are compressed, API answers are not, and live events arrive one by one.

Automated checks: 353 backend unit tests, 4 admin integration tests and 81 frontend tests passed. The build passed.

## Notes

- Not measured in production with an admin login, so the real time saved there is still open.
- The health report itself can still take up to 30 s if Ollama has to load its model. It now runs in the background.
- If Ollama does not answer within the limit, it is reported as failed.
- The nginx change needs a reload or restart of the nginx container after the deployment.

## Screenshot

**The users are visible while the health checks are still running**

<img src="step1.png" width="420" alt="The users are visible while the health checks are still running">
