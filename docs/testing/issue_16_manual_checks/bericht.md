# Verification report: issue #16

**Keep every requirement when normalizing job posts**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Job post from the issue | **Passed** | Before: 1 of 6 content lines kept, `compensation: 2`. After: 6 of 6 kept, no compensation. |
| 2 | Backend unit tests | **Passed** | 130 passed (98 on `main`) |

Checks with a real model used `qwen2.5-coder:7b` on local Ollama and an invented CV.

The fixes for #14, #15, #16 and #17 were also merged together in a test tree: no conflicts, 171 unit tests passed.

## Notes

- Unknown headings stay in the text as content, so nothing is lost, but their lines are grouped under the previous section.
- `contract_type` and `work_mode` still fall back to "full-time" and "on-site" when the post does not say. That is outside this issue.
