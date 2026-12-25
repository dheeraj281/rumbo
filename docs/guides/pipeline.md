---
description: >
  Pipeline orchestration standard — data contracts between stages, error handling,
  per-run quota cap, and how to add a new platform. Read before changing data flow
  or adding a platform module.
---

# Pipeline Standard

The pipeline is a **pure orchestrator**. It calls modules in order and passes data
between them. It contains no logic. If you are adding an `if` statement to
`pipeline.py`, it belongs in a module instead.

Architecture detail (module layers, full data flow diagram): `docs/guides/architecture.md`

---

## Stage Contracts

Each stage has a fixed input type and output type. These are the contracts — do not
break them without updating the downstream stage and its tests.

| Stage | Input | Output |
|---|---|---|
| `discovery` | `PipelineConfig` | `list[SubstackPost]` ranked by engagement |
| `analyzer` | `list[SubstackPost]`, `VoiceProfile` | `list[PostAnalysis]` |
| `generator` | `list[PostAnalysis]`, `VoiceProfile` | `list[BaseDraft]` |
| `storage.save_drafts` | `list[BaseDraft]` | — |

All types are Pydantic models. Never pass raw dicts between stages.

---

## Error Handling

| Error type | Action |
|---|---|
| `QuotaExceededError` from any API call | Halt immediately. Log clearly. Do not continue. |
| `AuthError` | Halt immediately. Do not retry. |
| `VoiceProfileMissingError` | Halt. Instruct the user to run `--rebuild-voice`. |
| `UpstreamError` after 3 retries | Halt this platform's run. Log. Continue other platforms. |
| LLM validation error (bad structured output) | Retry the LLM call once. If it fails again, skip that post and log. |
| Empty discovery result | Log a warning and exit cleanly. Not an error. |

**Halt means halt.** On `QuotaExceededError` or `AuthError`, stop all pipeline
activity for that platform for the rest of the run. Never partially continue.

---

## Per-Run Quota Cap

Enforced at the top of each platform `pipeline.py` before any API call:

```python
PER_RUN_LIMIT = 5  # max calls per endpoint per run

run_counter: dict[str, int] = {}

def _check_run_quota(endpoint: str) -> None:
    run_counter[endpoint] = run_counter.get(endpoint, 0) + 1
    if run_counter[endpoint] > PER_RUN_LIMIT:
        raise RuntimeError(f"Per-run cap exceeded for {endpoint}")
```

This is separate from the monthly quota check in `_http.py`. Both must be in place.

---

## Adding a New Platform

Mirror `src/substack/` exactly. No structural deviation.

1. Create `src/<platform>/` with `api.py`, `_http.py`, `_models.py`, `discovery.py`,
   `analyzer.py`, `generator.py`, `pipeline.py`
2. Create `<PlatformGenerator>` extending `BaseGenerator` in `generator.py`
3. Add platform feature folder: `docs/features/XX-<platform>-api/`
4. Register in `pipeline.py` (master runner) under a platform name constant
5. Add platform to `docs/ROADMAP.md`

The generic patterns for the HTTP client, retry, quota, and testing are in
`docs/guides/api.md`. Platform-specific details go in the feature's `DESIGN.md`.

---

## Running the Pipeline

```bash
# Single platform
uv run python pipeline.py --platform substack

# All configured platforms
uv run python pipeline.py

# Rebuild voice profile before running
uv run python pipeline.py --rebuild-voice --platform substack
```

The master `pipeline.py` calls each platform's `pipeline.py` sequentially.
A failure in one platform does not abort others (except `AuthError` and
`QuotaExceededError` which are global — halt everything).
