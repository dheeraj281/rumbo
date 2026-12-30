# Tasks: Pipeline

## Status legend
- [ ] not started
- [~] in progress
- [x] done

---

- [x] 1. Add `AnalyzerResult` and update `run_analyzer()` return type
  files: `src/substack/analyzer.py`, `tests/substack/test_analyzer.py`
  proof: `uv run pytest tests/substack/test_analyzer.py -v` — existing tests pass; new tests assert `AnalyzerResult` fields (`posts_analyzed`, `notes_analyzed`, `skipped`, `errors`)

- [x] 2. Add `pipeline_runs` table and storage functions
  files: `src/core/storage.py`, `tests/core/test_storage.py`
  proof: `uv run pytest tests/core/test_storage.py -v` — new tests cover `setup_pipeline_db()` (idempotent), `save_pipeline_run()` (inserts row, returns id), and that `init_db()` creates the table

- [x] 3. Create `src/substack/pipeline.py` with `PipelineResult` and `run_pipeline()`
  files: `src/substack/pipeline.py`, `tests/substack/test_pipeline.py`
  proof: `uv run pytest tests/substack/test_pipeline.py -v` — 11 tests cover:
    - successful run assembles counts from all three step results
    - `QuotaExceededError` in discovery → `status="discovery_failed"`, generator not called
    - `QuotaExceededError` in analyzer → `status="quota_exceeded"`, generator not called
    - `QuotaExceededError` in generator → `status="quota_exceeded"`, run still persisted
    - per-item LLM error in analyzer → `skipped` incremented, run continues
    - per-item LLM error in generator → `skipped` incremented, run continues
    - `save_pipeline_run()` called exactly once per run

- [x] 4. Create top-level `pipeline.py` CLI entry point
  files: `pipeline.py`
  proof: `uv run python pipeline.py --platform substack` exits 0 on success;
         `uv run python pipeline.py --help` prints usage;
         `uv run mypy pipeline.py` passes clean

- [x] 5. Run full check suite and confirm all pass
  files: none
  proof: `bash scripts/check.sh` — ruff clean, mypy clean, 237 tests pass
