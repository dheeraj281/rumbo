---
name: wrap-up
description: >
  End-of-session save ritual. Runs a full security scan on working tree files,
  verifies the build, updates all session docs, and outputs a handoff checklist
  so the next session resumes cold without losing momentum.
allowed-tools:
  - Bash(git status)
  - Bash(git diff *)
  - Bash(git log *)
  - Bash(bash scripts/check.sh)
  - Bash(sqlite3 *)
---

# /wrap-up

End-of-session save ritual. Run this before closing every session.

---

## Steps

### 1. Git state
Run `git status` and `git log --oneline -5`.
Identify the active feature from `docs/PROGRESS.md`.

### 2. Security scan — flag every file that matches any of these
Walk every untracked and modified file in `git status` output:

| Risk | What to look for |
|---|---|
| Credentials | Any file named `.env`, `.env.*`, `secrets.*`, `credentials.*`, `*.pem`, `*.key` |
| Hardcoded secrets | Any file containing `APIDIRECT_API_KEY`, `OPENAI_API_KEY`, or any string matching `sk-`, `Bearer ` as a literal value in code |
| Real data in fixtures | Test fixture files (`tests/fixtures/`) containing real post IDs, real usernames, real publication slugs from production |
| Live API calls in tests | Any `test_*.py` file importing `httpx` or `requests` without a `respx` mock or recorded fixture |
| Scratch scripts | One-off scripts, curl commands, seed scripts created during the session that were not planned as production code |
| Debug output | `print()` statements logging full API responses, tokens, or model outputs that may contain user data |

If any are found: list them under "Files to review before committing" in the output. Do not proceed silently.

### 3. Build verification
Run `bash scripts/check.sh`.
Record whether it passes or the specific failure. Never report "likely passes" — run it.

### 4. API budget check
If `rumbo.db` exists, run:
```
sqlite3 rumbo.db "SELECT endpoint, count, month FROM api_usage ORDER BY count DESC;"
```
Flag any endpoint at or above 40 calls this month (warning threshold).
If DB does not exist yet, skip this step and note it.

### 5. Update session documents — in this order

**a. Active feature TASKS.md**
Read `docs/features/<active-feature>/TASKS.md`.
Check off every task completed this session. Do not check off tasks that are partially done.

**b. ROADMAP.md**
Update the status of the active feature if it changed:
- `⚪ todo` → `🔵 in progress` (first task started)
- `🔵 in progress` → `✅ done` (all tasks checked, check.sh passes)
- `🔵 in progress` → `🟡 blocked` (blocker exists)

**c. PROGRESS.md** (rewrite, do not append, keep under 30 lines)
```
Active feature: <folder name, e.g. 01-api-client>
Status: <one line — what state it is in>

Done:
- <specific thing completed, with file name if relevant>
- <specific thing completed>

Decisions:
- <decision made this session and the reason>

Next:
- <exact next task — specific enough to start without re-reading everything>
- <second task if relevant>

Blockers:
- <blocker> — <what needs to happen to unblock>
```

### 6. Suggest commit message
Review `git diff` for all staged and unstaged changes.
Compose a commit message following this format:
```
<type>(<scope>): <short imperative summary>

<optional body: what changed and why, if not obvious>

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>
```
Types: `feat` · `fix` · `refactor` · `test` · `docs` · `chore`
Scope: module name, e.g. `api-client`, `discovery`, `voice-profile`

Do not run `git add`, `git commit`, or `git push`. Present the message only.

---

## Output format

```
## Wrap-up — <date>

### Active feature
- Feature: <folder name>
- Build: <passes | fails: <error summary>>
- API budget: <clean | WARNING: <endpoint> at <n>/50 calls>

### Completed this session
- <specific item — file or function name where relevant>
- <specific item>

### Decisions made
- <decision> — <reason>

### Next session — pick up here
- <first task> — <one line of context>
- <blocker if any> — <what is needed to unblock>

### Files to review before committing
<List flagged files with one-line reason each.
If nothing found: "Nothing flagged — working tree looks clean.">

### Suggested commit message
<formatted commit message block>

### Before you close
- [ ] No .env or secret files staged
- [ ] No hardcoded API keys in modified files
- [ ] No live API calls in test files
- [ ] Debug print statements removed or gated behind a flag
- [ ] scripts/check.sh passes
- [ ] docs/PROGRESS.md reflects where to pick up next session
```
