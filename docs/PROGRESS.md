Active feature: 07-dashboard
Status: not started — all feature 06 tasks complete, check.sh passes (237 tests)

Done (06-pipeline):
- src/substack/analyzer.py: AnalyzerResult dataclass; run_analyzer() returns it
- src/substack/generator.py: GeneratorResult extended with skipped/errors; per-item skip-and-continue
- src/core/storage.py: pipeline_runs table, setup_pipeline_db(), save_pipeline_run()
- src/substack/pipeline.py: PipelineResult + run_pipeline() (discovery → analyzer → generator)
- pipeline.py: top-level CLI (--platform, --rebuild-voice --username); exits 1 on non-ok status
- 237 tests passing; 11 new pipeline tests cover all must-never guarantees

Decisions:
- GeneratorResult.skipped/errors added with defaults — non-breaking change
- Module-level imports in pipeline.py for test patchability (no circular imports)
- APScheduler deferred to feature 08/09 — pending free hosting research (Render, Railway, Fly.io free tiers differ on always-on worker support); pipeline is pure async so no changes needed when scheduler arrives
- update_draft_status() deferred to feature 07 (dashboard needs it)

Next:
- Start feature 07-dashboard — run /plan-feature before touching any file
- Dashboard reads pipeline_runs (run history) and drafts (review queue) via storage.py
- Needs update_draft_status(draft_id, status) storage helper (approve/reject/post)

Blockers:
- None
