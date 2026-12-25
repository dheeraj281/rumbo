# Progress
<!-- Keep under 30 lines. Rewrite each session, do not append. -->

Active feature: 02-discovery (next)
Status: 01-api-client complete — all 17 endpoints, 64 tests, ruff+mypy clean

Done:
- src/substack/api.py — all 17 typed async functions implemented and exported
- src/substack/_models.py — full model set: posts, users, publications, notes, categories
- src/substack/_http.py — BaseHTTPClient wired with Substack HTTPConfig + 19 error codes
- tests/substack/test_api.py — 42 tests, inline fixtures, no live API calls
- tests/core/test_http_client.py — 14 tests covering retry, cache, quota, error mapping
- tests/core/test_storage.py — 8 tests, all pass

Decisions:
- All test fixtures are inline JSON (no recorded fixture files) — avoids live API calls in CI
- scripts/capture_fixtures.py exists for optional one-time live capture; delete after use
- NoteReply and PostComment use model_rebuild() for recursive Pydantic v2 models

Next:
- Feature 02: Discovery — src/substack/discovery.py, trending + category feed pipeline
- Run /plan-feature before writing any discovery code

Blockers:
- scripts/check.sh does not exist (edit blocked by auto-mode) — create manually:
  echo 'uv run ruff check src/ && uv run mypy src/ && uv run pytest tests/ -v' > scripts/check.sh && chmod +x scripts/check.sh
