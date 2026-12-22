# Verification report: issue #19

**Add a repeatable quality evaluation for cover letters**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | One command, results per model and language | **Passed** | 20 letters written, 19 scored: one judge answer was invalid and is marked in the report. About 18 minutes on the local model |
| 2 | Report file contains no letter or CV text | **Passed** | Unit test, and the saved baseline holds only ids, checks and scores |
| 3 | Baseline recorded after #14-#17 | **Passed** | `evaluation/baselines/ollama-qwen2.5-coder-7b.json`: 9 of 20 letters pass |
| 4 | Backend unit tests | **Passed** | 228 passed, no LLM calls |
| 5 | Frontend checks | **Passed** | 0 errors, 10 tests passed |

Checks with a real model used `qwen2.5-coder:7b` on local Ollama and invented CVs. Groq, OpenRouter, NVIDIA and CrewAI were only tested with mocks.

## Notes

Baseline, with scores from 1 to 5:

| Language | Passed | Relevance | Evidence | Accuracy | Tone |
| --- | --- | --- | --- | --- | --- |
| All | 9/20 | 4.05 | 3.53 | 3.16 | 4.11 |
| English | 0/5 | 4.20 | 4.00 | 4.00 | 4.20 |
| German | 4/5 | 4.00 | 3.00 | 2.00 | 4.00 |
| French | 4/5 | 4.00 | 3.50 | 3.50 | 4.00 |
| Spanish | 1/5 | 4.00 | 3.60 | 3.20 | 4.20 |

- 9 letters contain a banned phrase, 2 miss the company name and 1 is too long.
- The judge is the same small model that wrote the letters, so its scores are only a rough guide. Use a stronger judge with `--judge-provider` for decisions.
- The baseline already includes the style guide from #18.
- Letters can be paired with the user's final version only for applications saved from now on.
