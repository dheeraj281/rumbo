---
name: security-check
description: >
  Security review of current changes. Run after any task that touches
  API calls, LLM interaction, secrets handling, user data, storage,
  or external dependencies. Reports file:line, abuse scenario, and fix.
allowed-tools:
  - Bash(git diff *)
  - Bash(git status)
---

# /security-check

Security review of the current diff. Run after every task that touches
the boundary between Rumbo and the outside world.

---

## Scope

Review only `git diff` and the files it directly calls or imports.
Do not audit unrelated files. Do not audit the entire codebase unless asked.

---

## Checks

### 1. Secrets and credentials
- No API key, token, or secret literal appears in any modified file.
  Patterns to flag: `sk-`, `Bearer `, `APIDIRECT_API_KEY=`, `OPENAI_API_KEY=` as hardcoded values.
- Secrets are read exclusively from environment variables (`os.environ` or `pydantic-settings`).
- No secret is logged, printed, or included in an error message.
- No `.env` file is modified or created by code (only by the developer manually).

### 2. API Direct quota and cost
- Every new or modified API call in `src/substack/api.py` respects the shared HTTP client's
  retry policy, error mapping, and concurrency limit (max 10 in-flight per endpoint).
- `pages` defaults to `1` on every paginated endpoint. Any override is explicit and documented.
- On HTTP 402 or `monthly_limit_exceeded`, the pipeline halts — it does not silently continue.
- The `api_usage` table is incremented on every successful call.
- No endpoint is called more than 5 times in a single pipeline run.

### 3. LLM calls
- LLM calls exist only in `src/substack/analyzer.py` and `src/substack/generator.py`
  (and their equivalents in other platform modules).
  Flag any LLM call found in `api.py`, `discovery.py`, `storage.py`, `pipeline.py`,
  `delivery/dashboard.py`, or `scheduler.py`.
- Structured outputs via Pydantic `response_format` are used for every LLM call.
  Flag any `json.loads()`, `eval()`, or manual JSON string parsing of an LLM response.
- Token usage (`prompt_tokens`, `completion_tokens`) is logged on every LLM call.
- No raw user post content or personal data is sent to OpenAI beyond what the prompt requires.

### 4. Architecture boundaries
Verify the modified files do not violate these:
- `src/core/` does not import from `src/substack/`, `src/twitter/`, or `src/reddit/`.
- `delivery/dashboard.py` does not import from `src/core/generator.py` or any platform generator.
- `delivery/dashboard.py` only reads from `storage.py` — it contains no business logic.
- `pipeline.py` (master runner) imports platform pipelines only — no direct module logic.

### 5. Input handling
- No value from an external API response is passed directly to a SQL query without
  parameterisation.
- No value from an external API response is rendered as raw HTML in the dashboard
  without escaping.
- Post IDs, user IDs, publication IDs are treated as opaque strings — never interpolated
  into shell commands or file paths.

### 6. Test coverage of "must never" items
Read `docs/features/<active-feature>/SPEC.md`.
For every item in the "Must never" list, verify a test exists that attempts to trigger it
and asserts it does not happen. Flag any must-never without a corresponding test.

### 7. Dependencies
For every new package added to `pyproject.toml`:
- Confirm it is a real, maintained package (not a typosquat).
- State why an existing package or the standard library is insufficient.
- Note the licence if it is not MIT, Apache-2.0, or BSD.

---

## Output format

For each finding:
```
[SEVERITY] file:line
Issue: <what is wrong>
Abuse scenario: <how this could be exploited or cause data loss / cost overrun>
Fix: <specific change required>
```

Severity levels:
- `[CRITICAL]` — secret exposure, data exfiltration, quota bypass
- `[HIGH]` — architecture boundary violation, missing must-never test, unvalidated input to query
- `[MEDIUM]` — missing token logging, hardcoded model name, unescaped output
- `[LOW]` — style issue with security implication, missing default on paginated param

If no issues are found:
```
Security check complete — no issues found.
Checked: <list of checks run>
Note: This confirms the diff looks clean. It is not a guarantee of full system security.
```

Do not write "the code is secure." That statement is never true.
