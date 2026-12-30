Active feature: 07-dashboard
Status: complete — all 10 tasks done, 252 tests passing, security review clean

Done:
- 7 new storage functions in src/core/storage.py (get_pending_drafts, get_approved_drafts,
  get_draft_counts, get_recent_pipeline_runs, get_post_by_url, update_draft_status,
  update_draft_content) with 17 new tests in tests/core/test_storage.py
- delivery/dashboard.py: all routes (GET /, approve/reject/edit, GET+POST /polish,
  POST /polish/save, GET /runs)
- delivery/templates/: base.html, queue.html, polish.html, runs.html,
  partials/draft_card.html
- delivery/static/style.css: full visual spec (Instrument Sans + Spectral,
  13 CSS colour tokens, sidebar, stat bar, draft cards, relevance bar)
- delivery/static/app.js: copy-to-clipboard, inline edit toggle, type toggle
- Added python-multipart dependency for form handling
- Security fix: replaced tojson in onclick attributes with data-* attributes
  (stored XSS — draft_card.html:47,66)

Decisions:
- Post tab is UI-only placeholder (v2) — no type=post drafts generated yet
- Note/Post toggle on polish page both call note generator (no backend change)
- Comment enrichment joins discovered_posts on source_post_url for title/author
- ORDER BY run_at DESC, id DESC as tiebreaker for deterministic run ordering
- data-* attributes for draft content in JS handlers (security hardening)

Next:
- Feature 08 (Scheduler): APScheduler 1-2x/day cron for pipeline.py
  Run /plan-feature to spec it out before touching any code

Blockers:
- None
