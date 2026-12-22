# Verification report: issue #18

**Use one style guide for all cover letter prompts**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Local letters in English and German | **Passed** | Complete, right salutation, one sign-off (211 and 261 tokens) |
| 2 | Every rule once per prompt, no signature request | **Passed** | Unit tests for all four languages |
| 3 | Examples contain no banned phrase | **Passed** | Unit tests for all four languages |
| 4 | Examples reviewed by a fluent speaker | **Open** | Needs a person, see notes |
| 5 | Backend unit tests | **Passed** | 196 passed |

Checks with a real model used `qwen2.5-coder:7b` on local Ollama and invented CVs. Groq, OpenRouter, NVIDIA and CrewAI were only tested with mocks.

## Notes

- **Still open:** the four example letters in `style_guide.py` need a review by fluent speakers. They were written for this change and only checked automatically.
- The small local model still uses banned phrases at times, such as "I am excited to apply". The checks from #19 detect this, and the selection from #20 prefers other letters.
