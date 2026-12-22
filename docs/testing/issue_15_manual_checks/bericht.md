# Verification report: issue #15

**Remove signatures without cutting letters**

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Letter with "I sincerely believe" and a real signature | **Passed** | Before: 53 of 128 characters kept. After: all 128 kept, signature removed. |
| 2 | Backend unit tests | **Passed** | 121 passed (98 on `main`) |

Checks with a real model used `qwen2.5-coder:7b` on local Ollama and an invented CV.

The fixes for #14, #15, #16 and #17 were also merged together in a test tree: no conflicts, 171 unit tests passed.

## Notes

- A sign-off on the same line as the last sentence ("... to you. Sincerely, Jane") is now kept. Removing it would risk cutting real text again.
