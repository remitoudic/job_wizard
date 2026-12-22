# Verification report: issue #14

**Give every model the job description and the relevant CV content**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Local letter uses the job description | **Passed** | Before: "complex problems", "growth and success". After: "LogiFlow's mission of cutting delivery delays and improving parcel tracking efficiency". Real model, one run each. |
| 2 | Full-size local prompt fits the context | **Passed** | 2,412 prompt tokens for German text, leaving 1,684 of 4,096 for the answer |
| 3 | Backend unit tests | **Passed** | 110 passed (98 on `main`) |

Checks with a real model used `qwen2.5-coder:7b` on local Ollama and an invented CV.

The fixes for #14, #15, #16 and #17 were also merged together in a test tree: no conflicts, 171 unit tests passed.

## Notes

- Remote prompts were checked with mocked models. No Groq, OpenRouter or NVIDIA request was made.
- Remote prompts are longer than before, so they use more of the providers' token quotas. Lower the `PROMPT_*` limits if rate limits appear.
