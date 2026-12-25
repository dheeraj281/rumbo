---
name: checkpoint
description: >
  Mid-session state save. Flags high-risk files in the working tree,
  updates PROGRESS.md and the active feature's TASKS.md, and outputs a
  brief status so work can pause and resume without losing context.
allowed-tools:
  - Bash(git status)
  - Bash(git diff *)
  - Bash(git log *)
---

# /checkpoint

Mid-session save. Use when switching context, pausing for a break, or
handing off to another session mid-task.

---

## Steps

### 1. Git state
Run `git status`.
Identify the active feature from `docs/PROGRESS.md`.

### 2. Quick security scan
Walk the modified and untracked file list from `git status`.
Flag immediately if any of these are present:

- A file named `.env`, `.env.*`, or `secrets.*`
- Any Python file containing a string literal that looks like an API key:
  patterns `sk-`, `Bearer `, or the env var names `APIDIRECT_API_KEY` / `OPENAI_API_KEY` as a hardcoded value
- A test file that imports `httpx` or `requests` without `respx` or a recorded fixture

If flagged: list in output and **stop** — do not update docs until the developer
acknowledges the flag. This is not optional.

### 3. Update active feature TASKS.md
Read `docs/features/<active-feature>/TASKS.md`.
Mark tasks completed so far this session. If a task is partially done,
add a note in-line: `<!-- in progress: <what is done vs remaining> -->`.
Do not check off work that has not been verified.

### 4. Rewrite PROGRESS.md
Overwrite `docs/PROGRESS.md` with current state (keep under 30 lines):

```
Active feature: <folder name>
Status: <one line>

Done:
- <completed items this session>

Decisions:
- <decisions made and why>

Next:
- <exact next task>

Blockers:
- <any blocker>
```

---

## Output format

```
## Checkpoint — <time>

### Active feature
- Feature: <folder name>
- Status: <in progress | blocked | nearly done>

### Progress so far
- <done item>
- <done item>

### Resuming at
- <next task> — <brief context>

### Flags
<List any flagged files. If clean: "No flags — working tree looks safe.">
```
