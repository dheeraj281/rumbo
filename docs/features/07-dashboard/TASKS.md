# Tasks: Dashboard

---

- [x] 1. Add new storage functions to src/core/storage.py:
         `get_pending_drafts`, `get_approved_drafts`, `get_draft_counts`,
         `get_recent_pipeline_runs`, `get_post_by_url`,
         `update_draft_status`, `update_draft_content`
         | files: `src/core/storage.py`, `tests/core/test_storage.py`
         | proof: `uv run pytest tests/core/test_storage.py -v`

- [x] 2. Verify / add jinja2 and python-multipart dependencies; set up FastAPI app in
         delivery/dashboard.py with Jinja2Templates, StaticFiles, and stub GET /
         | files: `pyproject.toml`, `delivery/dashboard.py`
         | proof: `uv run uvicorn delivery.dashboard:app --port 8000` starts without error

- [x] 3. Build base.html template and style.css with sidebar nav (Review queue,
         Polish a draft, Run history), Rumbo logo in accent orange, full colour palette
         and font imports (Instrument Sans + Spectral)
         | files: `delivery/templates/base.html`, `delivery/static/style.css`
         | proof: `GET /` returns 200 with sidebar visible in browser

- [x] 4. Build GET / route and queue.html — stat bar (waiting/approved counts + last run),
         tab bar (Notes/Posts/Comments with counts), server-side tab/status/sort/search
         filtering, draft cards for needs_review drafts (content + badges + metadata
         column + Approve/Edit/Reject buttons)
         | files: `delivery/dashboard.py`, `delivery/templates/queue.html`
         | proof: `uv run pytest tests/delivery/test_dashboard.py::test_queue_renders_pending_drafts -v`

- [x] 5. Build POST /drafts/{id}/approve, /reject, /edit route handlers + tests;
         approve calls update_draft_content then update_draft_status; edit calls
         update_draft_content only; reject calls update_draft_status("rejected")
         | files: `delivery/dashboard.py`, `tests/delivery/test_dashboard.py`
         | proof: `uv run pytest tests/delivery/test_dashboard.py -k "approve or reject or edit" -v`

- [x] 6. Add approved drafts section to queue.html — cards show Copy text + Edit buttons,
         no Approve/Reject; app.js copy-to-clipboard handler and inline edit toggle
         | files: `delivery/templates/queue.html`, `delivery/static/app.js`
         | proof: `uv run pytest tests/delivery/test_dashboard.py::test_queue_renders_approved_drafts -v`

- [x] 7. Add "Replying to [title] by [author]" enrichment for comment cards — route
         handler calls get_post_by_url for each comment draft, passes enriched data
         to template; link uses source_post_url as href; falls back to raw URL if no match
         | files: `delivery/dashboard.py`, `delivery/templates/queue.html`
         | proof: `uv run pytest tests/delivery/test_dashboard.py::test_comment_card_replying_to -v`

- [x] 8. Build GET /polish and POST /polish routes + polish.html — type toggle
         (Note/Post, UI-only, Note default), keyword input, rough draft textarea,
         two-column layout; POST loads voice profile, calls generate_from_draft,
         renders result panel with editable textarea and Add to queue button;
         POST /polish/save saves draft and redirects to /
         | files: `delivery/dashboard.py`, `delivery/templates/polish.html`,
                  `tests/delivery/test_dashboard.py`
         | proof: `uv run pytest tests/delivery/test_dashboard.py -k "polish" -v`

- [x] 9. Build GET /runs route + runs.html — table with Started/Drafts/Result/Details
         columns; Result badges (Finished green, Quota exceeded amber, Discovery failed
         red); Details column shows human-readable error message derived from errors JSON
         | files: `delivery/dashboard.py`, `delivery/templates/runs.html`,
                  `tests/delivery/test_dashboard.py`
         | proof: `uv run pytest tests/delivery/test_dashboard.py -k "runs" -v`

- [x] 10. Final CSS pass — verify all badge colours, font sizes (14px UI / 18px Spectral
          for drafts), divider lines, relevance progress bar, button states, sidebar
          active state; run full check suite
          | files: `delivery/static/style.css`
          | proof: `bash scripts/check.sh`
