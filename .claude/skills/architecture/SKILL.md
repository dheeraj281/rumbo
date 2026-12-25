---
name: architecture
description: >
  Load the Rumbo architecture reference. Use before any task that touches
  module boundaries, adds an API call, changes data flow, extends the generator,
  or modifies the pipeline. Do not load for isolated single-module changes.
---

# /architecture

Load the architecture reference for Rumbo.

See [`docs/guides/architecture.md`](../../../docs/guides/architecture.md) for the full guide covering:

- Module layers: `core/`, `substack/`, `delivery/`, root runners
- Shared HTTP client and retry policy
- API budget enforcement and quota tracking
- `BaseGenerator` inheritance pattern
- Structured LLM outputs — why and how
- Voice profile cache-first pattern
- Pipeline as pure orchestrator
- Full data flow diagram
- SQLite database schema
- Quick reference paths
- Non-obvious decisions (the WHY behind each constraint)

## When to load this skill

| Task | Load architecture? |
|---|---|
| Adding a new API Direct endpoint | ✅ Yes — read HTTP client and budget sections |
| Extending `BaseGenerator` for a new platform | ✅ Yes — read generator pattern section |
| Changing data flow between pipeline stages | ✅ Yes — read data flow and orchestrator sections |
| Fixing a bug in a single function | ❌ No — read the function's own module only |
| Updating a Pydantic schema field | ❌ No — read `src/core/schemas.py` directly |
| Adding a UI route to the dashboard | ❌ No — read `delivery/dashboard.py` directly |
