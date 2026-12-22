# Verification report: issue #20

**Select the best cover letter instead of the first one**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Live race with two local letters, English | **Passed** | Both had one minor problem, so the first one won (`least_problems`) after 32 seconds |
| 2 | Live race with two local letters and the judge, German | **Passed** | Both passed the checks. The judge gave both 20 of 25, so the first one won. 52 seconds in total |
| 3 | A letter with a problem never beats a valid one | **Passed** | Unit tests with mocked models |
| 4 | Judge error or timeout, empty window, late letters, provider failover | **Passed** | Unit tests with mocked models |
| 5 | Log without letter or CV text | **Passed** | Unit test, and the live log shows only names, checks, scores and the reason |
| 6 | Page keeps the chosen letter | **Passed** | Component tests, the first two fail on the old page |
| 7 | Backend unit tests | **Passed** | 241 passed |
| 8 | Frontend checks | **Passed** | 0 errors, 14 tests passed |

Checks with a real model used `qwen2.5-coder:7b` on local Ollama and invented CVs. Groq, OpenRouter, NVIDIA and CrewAI were only tested with mocks.

## Notes

- Users wait longer for the first letter: up to 20 seconds, plus up to 10 for the judge. The window ends early when all models have finished.
- The live races used longer limits (90 and 60 seconds), because both writers and the judge shared one local GPU. Test the default times with your real providers.
- Judging needs one extra request to the active provider per letter job.
- With only the local model there is no judge.
