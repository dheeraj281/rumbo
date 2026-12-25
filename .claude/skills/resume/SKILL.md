---
name: resume
description: >
  Start-of-session reload. Reads PROGRESS.md, checks git state for drift,
  loads the active feature's docs, and outputs a ready-to-work context
  summary so the session starts immediately without re-reading everything.
allowed-tools:
  - Bash(git status)
  - Bash(git log *)
  - Bash(git diff *)
---

# /resume

Start-of-session reload. Always run before touching any code.

---

## Steps

### 1. Read session state
Read `docs/PROGRESS.md`.
Extract:
- Active feature (folder name)
- Last known status
- What was done last session
- What to pick up next
- Any open blockers

### 2. Git state check
Run `git status` and `git log --oneline -5`.

Compare against `docs/PROGRESS.md`:
- Are there uncommitted changes from the last session? If yes, list them and ask the developer whether to continue with them or stash.
- Are there untracked files that look like session artefacts (scratch scripts, one-off fixtures)? Flag them.
- Is the working tree clean and matching expectations? Confirm.

### 3. Load active feature context
Read these files for the active feature — in this order, only what is needed:

| File | Always load | Load if next task needs it |
|---|---|---|
| `docs/features/<active>/SPEC.md` | ✅ | — |
| `docs/features/<active>/TASKS.md` | ✅ | — |
| `docs/features/<active>/DESIGN.md` | Only if next task involves architecture decisions | — |
| `docs/guides/api.md` | — | Next task adds or changes API calls |
| `docs/guides/pipeline.md` | — | Next task changes data flow between modules |
| `docs/guides/voice-profile.md` | — | Next task touches voice extraction or caching |

Do not load every guide. Load only what the next task requires.

### 4. Drift check
Compare loaded docs against git state.
Flag any of the following as drift:

- A file listed in TASKS.md as "not started" already exists in `src/`
- A file listed as "done" in TASKS.md does not exist or is empty
- Decisions recorded in DESIGN.md contradict what is actually in the code
- PROGRESS.md says "no blockers" but `git status` shows a broken or incomplete file

Report drift clearly. Do not silently accept it.

### 5. Output context summary
Produce the summary below and stop. Do not start implementation until the developer confirms.

---

## Output format

```
## Resumed — <date>

### Active feature
- Feature: <folder name and title>
- Last checkpoint: <date/time if known>
- Build: <last known status from PROGRESS.md>

### Where we left off
- <last completed item>
- <last completed item>

### Picking up at
- <next task> — <enough context to start immediately>
- <second task if relevant>

### Open blockers
<List blockers from PROGRESS.md. If none: "No blockers recorded.">

### State check
<Any drift between PROGRESS.md and git state.
If clean: "State matches last checkpoint — ready to continue.">

### Loaded context
- Spec: docs/features/<active>/SPEC.md ✅
- Tasks: docs/features/<active>/TASKS.md ✅
- <any additional guides loaded>

Ready to continue. Confirm to start.
```
