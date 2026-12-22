# Verification report: issue #21

**Write letters from matched evidence and check facts against the CV**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Better relevance and no loss of accuracy | **Not met** | 20 letters, before and after: relevance 3.95 to 4.00, accuracy 3.15 to 2.90. The job brief is therefore off by default |
| 2 | Unsupported claims are rewritten, lose or are shown with a warning | **Passed** | Unit tests with mocked models. In the evaluation: 1 letter with such a claim before, 0 after |
| 3 | Facts from the job description are not flagged | **Passed** | Unit test |
| 4 | One brief shared by all models, and letters without it after an error or timeout | **Passed** | Unit tests with mocked models |
| 5 | Live run with brief, two local letters | **Passed** | 2 of 3 requirements matched with evidence, valid letter chosen |
| 6 | Added time per request | **Measured** | Brief: 12 seconds in the live run on the local model, 0 when off. A rewrite is limited to 20 seconds and only happens when a claim is unsupported |
| 7 | Backend unit tests | **Passed** | 305 passed |
| 8 | Frontend checks | **Passed** | 0 errors, 15 tests passed |

Checks with a real model used `qwen2.5-coder:7b` on local Ollama and invented CVs. Groq, OpenRouter, NVIDIA and CrewAI were only tested with mocks.

## Notes

Evaluation with the brief and the rewrite, compared with the same code without them:

| | Without | With |
| --- | --- | --- |
| Letters that pass all checks | 9/20 | 8/20 |
| Relevance | 3.95 | 4.00 |
| Evidence | 3.40 | 3.40 |
| Accuracy | 3.15 | 2.90 |
| Tone | 4.20 | 4.05 |

- **Limits of this comparison:** one run each, and the small local model wrote, matched and judged. It does not show that the brief helps, and it cannot show how a stronger model behaves.
- **Before setting `JOB_BRIEF_ENABLED=true`:** repeat it with a remote provider: `--provider groq --judge`, with and without `--brief --correct-facts`.
- The brief times in the evaluation (12 to 64 seconds) are not reliable, because requests shared one GPU and the computer slept during the run.
- The fact check compares words and numbers. It does not notice a real fact credited to the wrong employer, and it misses some employer phrases in German and Spanish. It can also flag harmless numbers, such as "one of 3 reasons".
- CrewAI letters are checked but not rewritten.
