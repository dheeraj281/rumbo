---
name: plan-feature
description: >
  Turn a feature idea into an approved spec, design document, and task list.
  Must be run before writing any code for a new feature or behaviour change.
  Outputs docs into the correct feature folder and updates ROADMAP.md.
---

# /plan-feature

Spec-first feature planning. No code is written until the spec is approved.

---

## Steps

### 1. Identify the feature slot
Read `docs/ROADMAP.md`.
Match the feature being planned to its numbered folder (e.g. `01-api-client`).
If it is not on the ROADMAP, ask the developer to add it before continuing.

### 2. Ask clarifying questions — maximum 5
Ask only what is genuinely unclear. Always ask:

- What is the user-visible outcome when this feature is complete?
- What happens when an external call fails (API error, timeout, quota exceeded)?
- What is cached and for how long? What invalidates the cache?
- What is the quota or cost impact on API Direct or OpenAI per pipeline run?
- Is there any data that must never leave the system (user credentials, raw post content)?

Do not ask questions that can be answered by reading `docs/ROADMAP.md` or the existing SPEC template.

### 3. Write SPEC.md
Write to `docs/features/<feature-folder>/SPEC.md`.

The spec must include:
- **Goal:** one sentence — what is usable when this is done
- **Out of scope:** explicit list of what this feature does NOT do
- **Data:** what is created, read, changed, deleted; what must be retained
- **Acceptance criteria:** `Given / When / Then` format, one per testable behaviour
- **Must never:** hard invariants — security, quota, data integrity, architecture boundaries
- **Open questions:** anything that blocks approval (resolve before proceeding)

The "Must never" list must include at minimum:
- `A secret or API key appears in code, logs, or test fixtures`
- `A live API call is made during test runs`
- Any architecture boundary relevant to this feature (e.g. "LLM is called from api.py")

### 4. Stop and wait for approval
Output the completed spec and state clearly:

> "Spec written to `docs/features/<feature>/SPEC.md`. Review and confirm approval to proceed."

Do **not** write DESIGN.md or TASKS.md yet. Do not write any source code.

### 5. After approval — write DESIGN.md
Write to `docs/features/<feature-folder>/DESIGN.md`.

Must include:
- **Components:** files involved, one-line responsibility each
- **Data model:** Pydantic schemas, DB table definitions, field names and types
- **External services and cost limits:** which APIs are called, estimated cost per run
- **Data flow:** inputs → outputs at each step, with types
- **Decisions:** `<date> | <choice made> | <reason>`

### 6. After approval — write TASKS.md
Write to `docs/features/<feature-folder>/TASKS.md`.

Each task must be:
- Small enough to complete in one session (≤ 2 hours of focused work)
- Independently verifiable — has a specific proof command or test
- In dependency order — no task assumes another is done unless it is listed first

Format:
```
- [ ] 1. <task description> | files: <src/paths> | proof: <uv run pytest tests/... or bash scripts/check.sh>
```

### 7. Update ROADMAP.md
Change the feature status from `⚪ todo` to `🔵 in progress`.

---

## Rules

- Do not begin implementation before the developer types "approved" or equivalent.
- Do not create files outside `docs/features/<feature>/`.
- If the spec reveals a conflict with an existing architecture boundary in `CLAUDE.md`, flag it before proceeding.
- If the feature adds a new dependency, state the package name, version, and why the standard library or existing packages are insufficient.
