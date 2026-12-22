# Verification report: issue #17

**Apply the local output limit and reject cut-off letters**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | `OLLAMA_MAX_TOKENS=60` | **Passed** | Stopped at exactly 60 tokens and was rejected: "reached its output token limit before finishing the letter" |
| 2 | Default limit | **Passed** | Complete letters: German 321, French 235, Spanish 385 tokens (run with the fixes for #14, #15 and #16 applied too) |
| 3 | Backend unit tests | **Passed** | 104 passed (98 on `main`) |

Checks with a real model used `qwen2.5-coder:7b` on local Ollama and an invented CV.

The fixes for #14, #15, #16 and #17 were also merged together in a test tree: no conflicts, 171 unit tests passed.

## Notes

- CrewAI is not covered by the cut-off check. It sets no output limit of its own.
- The race still stops after 60 seconds, so a slow local model on a CPU can time out before it reaches 800 tokens. This was already the case, because the old cap had no effect.
