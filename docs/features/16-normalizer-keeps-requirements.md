# Issue #16: Keep every requirement when normalizing job posts

Reference: Issue #16

### 1. Problem

`normalize_job_post()` treated any line containing words such as "you will", "years of experience" or "remote" as a heading and dropped it.

- Noise words such as "recruitment" and "@" removed real content.
- Items of 10 characters or fewer, such as "Kafka", were dropped.
- "2M events per day" was reported as `compensation: 2`.
- HTML descriptions arrive as one line, so a single match could remove the whole text.

### 2. Solution proposed

- A line is a heading only when the whole line matches a known heading (English, German, French, Spanish) or "About <company>".
- "Location: Berlin" keeps its value.
- Noise patterns must match the whole line.
- Short items are kept, and HTML is turned into lines first.
- Compensation needs a currency or a pay period, and amounts in millions are ignored.

**Pass:** all content lines of the example in the issue are kept. **Fail:** any requirement or responsibility is missing.

### 3. Implementation plan

1. Replace the hint lists with whole-line heading patterns in `job_description_normalizer.py`.
2. Tighten the noise and money patterns.
3. Add HTML handling and safer sentence splitting.
4. Add English and German regression tests.

### 4. Testing strategy

#### Manual testing

1. Normalize the job post from the issue. Pass: 6 of 6 content lines are kept and no compensation is shown. Fail: any line is missing.

#### Unit tests

`tests/unit/test_job_description_normalizer.py`: both job posts, headings, noise, compensation, HTML and abbreviations.

#### Integration tests

None added. The existing integration tests need a running stack and are not part of CI.

#### End-to-end tests

Not applicable: backend-only change, and this repository has no browser end-to-end suite.
