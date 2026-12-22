# Issue #14: Give every model the job description and the relevant CV content

Reference: Issue #14

### 1. Problem

Only the CrewAI participant received the job description. All other models wrote from the title, the company and a short piece of the CV.

- `LLMService.generate_cover_letter()` never used `job_description` in the single-shot prompts.
- LinkedIn, StepStone, WWR and Arbeitnow return no `requirements`, so the prompt said "See description" with no description.
- The CV was cut to 1,500 characters (500 for the local model), and skills came last, so they were lost first.
- `Candidate skills` was always empty, because the frontend does not send `user_skills`.

### 2. Solution proposed

- All single-shot prompts contain the job description, marked as reference material. HTML from job sites is removed.
- Input limits are settings: `PROMPT_JOB_MAX_CHARS` and `PROMPT_CV_MAX_CHARS` (6,000), `LOCAL_PROMPT_JOB_MAX_CHARS` and `LOCAL_PROMPT_CV_MAX_CHARS` (3,000).
- A CV over the limit keeps its beginning (most recent experience) and its skills section.
- Skills from a stored CV fill `user_skills` when the request has none. Empty fields are left out.
- CrewAI's drafting task uses the same CV shortening instead of a 2,000-character cut.

**Pass:** every model's prompt contains the job description and skills when `requirements` is empty. **Fail:** any prompt lacks them, or contains "See description".

### 3. Implementation plan

1. Add `prompt_context.py` with `clean_job_text()`, `truncate_text()` and `fit_cv_text()`.
2. Add the four limits to `config.py` and the example environment file.
3. Build the remote and local prompts from the same function in `llm_service.py`.
4. Fill `user_skills` in the `/generate-cover-letter` route.
5. Use `fit_cv_text()` in `crewai_workflow.py`.

### 4. Testing strategy

#### Manual testing

1. Generate a letter with the local model and an empty `requirements` list. Pass: the letter refers to goals found only in the job description. Fail: it mentions only the title and company.
2. Send a prompt with all local limits reached. Pass: prompt plus 800 output tokens fit in 4,096 tokens.

#### Unit tests

`tests/unit/test_prompt_context.py`: prompts per model, omitted fields, limits, CV shortening, HTML removal and the route.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: backend-only change, and this repository has no browser end-to-end suite.
