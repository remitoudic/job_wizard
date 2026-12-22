# Issue #32: Tell the user when the connection is lost

### 1. Problem

If the event connection failed for good while a letter was being written, the page kept loading forever. The error was only written to the browser console.

A second problem became visible while fixing this: once the background letters were done, the server replayed only the last of them. A page that reconnected then showed that letter instead of the chosen one.

### 2. Solution proposed

- During an interruption the page shows "Connection interrupted. Reconnecting...". After a short drop the message disappears by itself.
- After 30 seconds without a connection, loading ends and the page shows "Connection lost" with a Retry button.
- Retry continues with the same job, so no second letter is written. If the letter was finished in the meantime, it appears.
- The stored job status now keeps the chosen letter. Live messages leave it out, because PostgreSQL limits their size.
- An event that is sent again no longer overwrites the user's edits.

**Pass:** a lasting outage ends with a Retry button that brings back the letter. **Fail:** the page keeps loading, or shows another letter than the chosen one.

### 3. Implementation plan

1. Add `src/lib/jobEvents.ts` for connecting, reconnecting and giving up.
2. Use it in `+page.svelte` and add the messages in English, German and French.
3. Add `primary` to the background events in `llm_service.py`, and leave it out of live notifications in `pubsub.py`.

### 4. Testing strategy

#### Manual testing

1. Block the event connection and start a letter. Pass: the reconnecting message appears, and after 30 seconds the Retry button.
2. Restore the connection and click Retry. Pass: the chosen letter appears, and only one generation was requested.

#### Unit tests

`src/routes/connection.test.ts`: short drop, browser gives up, lasting outage with Retry, repeated events. `tests/unit/test_letter_selection.py`: the chosen letter in the last event, and the size of live messages.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: this repository has no browser end-to-end suite. The manual steps run in a real browser with a simulated backend.
