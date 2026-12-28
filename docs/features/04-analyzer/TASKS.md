# Tasks: Analyzer

- [x] 1. Storage read/write helpers — `get_unprocessed_posts()`, `get_unprocessed_notes()`,
         `upsert_seen_post_analysis()`, `upsert_seen_note_analysis()`,
         `mark_post_processed()`, `mark_note_processed()`
         (`analysis_json` column already in `CREATE TABLE` — no migration needed)
         | files: `src/core/storage.py`
         | proof: `uv run pytest tests/core/test_storage.py -v`

- [x] 2. Prompt builders + response parser — `_compress_comments()`, `_compress_replies()`,
         `_build_post_prompt()`, `_build_note_prompt()`, `_parse_analysis()`
         (pure functions, no I/O; `_parse_analysis` returns `PostAnalysis` or raises `ValueError`)
         | files: `src/substack/analyzer.py`
         | proof: `uv run pytest tests/substack/test_analyzer.py::test_prompts -v`

- [x] 3. `analyze_post()` — fetches `post_details` + `post_comments`, calls LLM, returns
         `PostAnalysis | None` (None = skipped); handles `is_paid`, API errors, quota errors
         | files: `src/substack/analyzer.py`
         | proof: `uv run pytest tests/substack/test_analyzer.py::test_analyze_post -v`

- [x] 4. `analyze_note()` — fetches `note_details` for replies (body from arg), calls LLM,
         returns `PostAnalysis | None`
         | files: `src/substack/analyzer.py`
         | proof: `uv run pytest tests/substack/test_analyzer.py::test_analyze_note -v`

- [x] 5. `run_analyzer()` — reads unprocessed posts + notes, calls `analyze_post/note`,
         writes results to storage, marks processed; logs skips and errors; never aborts
         on a single-item failure
         | files: `src/substack/analyzer.py`
         | proof: `uv run pytest tests/substack/test_analyzer.py::test_run_analyzer -v`

- [x] 6. Full check pass
         | files: all modified
         | proof: `bash scripts/check.sh`
