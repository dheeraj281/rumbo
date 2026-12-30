# Spec: Pipeline
Status: draft

## Goal

Wire `run_discovery()` → `run_analyzer()` → `run_generator()` into a single orchestrated
run per platform. Add a top-level `pipeline.py` CLI entry point. Store each run's result
in a `pipeline_runs` table so the dashboard (feature 07) can display run history.

## Out of scope
- APScheduler-based scheduled runs — the pipeline function must be schedulable (async,
  no side effects outside of DB and stdout), but wiring it to a scheduler is a later feature
- Twitter / Reddit platforms — the top-level runner calls only `substack` for now;
  the multi-platform loop is stubbed and extensible
- Dashboard UI for run history — that is feature 07; this feature only writes the rows
- `generate_from_draft()` trigger — deferred to feature 07 per PROGRESS.md
- Retry logic beyond the skip-and-continue model defined below

## Changes to existing modules

### `src/substack/analyzer.py`
`run_analyzer()` currently returns `None`. Feature 06 changes its return type to
`AnalyzerResult` so the pipeline can record counts.

```python
@dataclass
class AnalyzerResult:
    posts_analyzed: int
    notes_analyzed: int
    skipped: int
    errors: list[str]
```

No other logic in `run_analyzer()` changes — only the return value.

## Data

### New table: `pipeline_runs`

| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK AUTOINCREMENT | |
| platform | TEXT NOT NULL | e.g. `substack` |
| posts_discovered | INTEGER NOT NULL DEFAULT 0 | |
| notes_discovered | INTEGER NOT NULL DEFAULT 0 | |
| sources_failed | TEXT NOT NULL DEFAULT '[]' | JSON list of failed source names |
| posts_analyzed | INTEGER NOT NULL DEFAULT 0 | |
| notes_analyzed | INTEGER NOT NULL DEFAULT 0 | |
| drafts_generated | INTEGER NOT NULL DEFAULT 0 | |
| skipped | INTEGER NOT NULL DEFAULT 0 | items skipped due to non-quota errors |
| status | TEXT NOT NULL | `ok` \| `quota_exceeded` \| `discovery_failed` |
| errors | TEXT NOT NULL DEFAULT '[]' | JSON list of error strings |
| run_at | TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')) | |

### New storage functions (added to `src/core/storage.py`)
- `setup_pipeline_db()` — creates `pipeline_runs`; called from `init_db()`
- `save_pipeline_run(result: PipelineResult) -> int` — inserts one row, returns id

### Reads
- `discovered_posts WHERE processed=0` — via `get_unprocessed_posts()` (existing)
- `discovered_notes WHERE processed=0` — via `get_unprocessed_notes()` (existing)
- `seen_posts.analysis_json` — via `get_analyses_for_generation()` (existing)

### Writes
- `discovered_posts.processed` — set by `run_analyzer()` (existing)
- `seen_posts.analysis_json` — set by `run_analyzer()` (existing)
- `drafts` — set by `run_generator()` (existing)
- `pipeline_runs` — set by `save_pipeline_run()` (new)

## New files

### `src/substack/pipeline.py`
Single public function: `run_pipeline() -> PipelineResult`.

Calls, in order:
1. `run_discovery()` — hard-stop on `QuotaExceededError` or `UpstreamError`
2. `run_analyzer()` — skip per-item on LLM errors; hard-stop on `QuotaExceededError`
3. `run_generator()` — skip per-item on LLM errors; hard-stop on `QuotaExceededError`

Assembles and returns `PipelineResult`. Caller saves it to `pipeline_runs`.

### `pipeline.py` (top-level, project root)
CLI entry point. Thin orchestrator — no business logic.

```
uv run python pipeline.py                     # runs all configured platforms
uv run python pipeline.py --platform substack # runs one platform
```

Calls the platform's `run_pipeline()`, saves `PipelineResult` to DB, prints summary
to stdout. Exits with code 1 if `status != "ok"`.

## `PipelineResult` dataclass

Defined in `src/substack/pipeline.py`:

```python
@dataclass
class PipelineResult:
    platform:          str
    posts_discovered:  int
    notes_discovered:  int
    sources_failed:    list[str]
    posts_analyzed:    int
    notes_analyzed:    int
    drafts_generated:  int
    skipped:           int
    status:            str   # "ok" | "quota_exceeded" | "discovery_failed"
    errors:            list[str]
    run_at:            str
```

## Failure philosophy

| Situation | Behavior |
|---|---|
| `QuotaExceededError` on any step | Hard stop — set `status="quota_exceeded"`, save result, exit |
| `UpstreamError` / `AuthError` on discovery | Hard stop — set `status="discovery_failed"`, save result, exit |
| LLM error on a single post or note in analyzer | Skip item, append to `errors`, increment `skipped`, continue |
| LLM error on a single draft in generator | Skip item, append to `errors`, increment `skipped`, continue |
| `sources_failed` from `DiscoveryResult` | Propagate into `PipelineResult.sources_failed`; do not stop |
| All other unexpected exceptions | Log, skip item, append to `errors`, increment `skipped` |

A run where all items succeeded sets `status="ok"` even if `sources_failed` is non-empty
(partial discovery is acceptable; quota breach is not).

## Acceptance criteria

- [ ] Given a clean DB with 3 discovered posts, when `run_pipeline()` runs, then
      `PipelineResult.posts_discovered >= 0`, `posts_analyzed == 3`, `drafts_generated > 0`,
      and one row is inserted in `pipeline_runs`.

- [ ] Given `run_analyzer()` raises `QuotaExceededError` on the second post, when
      `run_pipeline()` runs, then it stops immediately, `status="quota_exceeded"`,
      and `run_generator()` is never called.

- [ ] Given `run_discovery()` raises `UpstreamError`, when `run_pipeline()` runs,
      then it stops immediately with `status="discovery_failed"` and neither analyzer
      nor generator is called.

- [ ] Given one post causes an LLM error (non-quota) in `run_analyzer()`, when
      `run_pipeline()` runs, then `skipped == 1` and all other posts are analyzed.

- [ ] Given `--platform substack`, when `pipeline.py` runs, then only
      `src/substack/pipeline.py::run_pipeline()` is called.

- [ ] Given no `--platform` flag, when `pipeline.py` runs, then it calls all
      configured platforms (currently just `substack`).

- [ ] Given a successful run, when `pipeline.py` exits, then exit code is 0 and
      stdout shows counts for each step.

- [ ] Given `status="quota_exceeded"`, when `pipeline.py` exits, then exit code is 1.

- [ ] Given `run_analyzer()` now returns `AnalyzerResult`, when `bash scripts/check.sh`
      runs, then mypy, ruff, and pytest all pass with zero errors.

- [ ] Given all checks, when `bash scripts/check.sh` runs, then all existing 216 tests
      still pass and new tests bring the total higher.

## Must never
- [ ] `pipeline.py` (top-level) contains business logic — it orchestrates only
- [ ] `src/substack/pipeline.py` re-implements logic from discovery, analyzer, or generator
- [ ] A single run exceeds 5 API Direct calls per endpoint
- [ ] `run_analyzer()`'s skip-and-continue behavior changes — only the return type changes
- [ ] A `pipeline_runs` row is omitted when the run ends in `quota_exceeded` or
      `discovery_failed` — partial results must always be persisted
- [ ] A live API or LLM call is made during test runs
- [ ] A secret or API key appears in code, logs, or test fixtures

## Open questions
- None. All resolved 2026-12-30.
