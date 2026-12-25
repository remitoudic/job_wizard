# Issue #51: Admin page loads slowly because the user list waits for all health checks

### 1. Problem

The admin page showed "Loading users from backend..." until every external service had been checked.

**Causes:** the page waited for the users and the health report together. The health report ran seven checks one after another, and the Ollama check generates text without a time limit. The page also waited a fixed 500 ms for the login check, and nginx did not compress JavaScript and CSS.

### 2. Solution proposed

- The user list appears as soon as it arrives. The health report loads in the background and still shows the alert banner.
- All health checks run at the same time. Limits: 5 s for each service, and 25 s more for the Ollama answer, because the model may have to be loaded first.
- A check over its limit is reported as an error. The response format does not change.
- Only one health report is loaded at a time.
- The page waits for the actual login check.
- nginx compresses HTML, JavaScript, CSS and SVG. API answers and live events are not compressed.

**Pass:** the users are visible while the checks are still running. **Fail:** the list waits, or one slow service hides the results of the others.

### 3. Implementation plan

1. `debug.py`: one function per check, run together with `asyncio.gather` and time limits.
2. `admin/+page.svelte`: load users and health separately.
3. `auth.ts`: `initialize()` can be awaited, and calls at the same time share one request.
4. `nginx.conf`: turn on gzip.

### 4. Testing strategy

#### Manual testing

1. Open `/admin` with a health check that takes long. Pass: the users appear at once. Fail: "Loading users from backend..." stays.
2. Refresh `/admin` with a login check that takes over 500 ms. Pass: the admin page appears. Fail: the start page appears.
3. Start nginx with this configuration. Pass: JavaScript is compressed, and live events arrive one by one. Fail: no `Content-Encoding`, or events arrive together.

#### Unit tests

`tests/unit/test_debug_health.py`: checks at the same time, limits and errors. `tests/unit/test_nginx_config.py`: compressed types. `src/routes/admin/admin.test.ts`: users before health, failed health, slow login and no second run.

#### Integration tests

`tests/integration/test_admin.py` covers the response format and access rights.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite.
