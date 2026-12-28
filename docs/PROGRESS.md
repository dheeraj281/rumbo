Active feature: 06-pipeline
Status: not started — 05-generator complete, ready to plan 06-pipeline

Done (05-generator):
- storage.py: setup_generator_db(), save_draft(), get_analyses_for_generation()
- schemas.py: BaseDraft updated — added source, angle_used; status default → needs_review
- core/generator.py: BaseGenerator — generate_from_draft() abstract; generate_comment(draft_type); generate_content(list[PostAnalysis])
- substack/generator.py: _slop_check(), _voice_summary() (full voice context), generate_comment(), generate_content(), generate_from_draft(), run_generator()
- tests/substack/test_generator.py: 22 tests (all passing) using _MockLLMClient
- tests/core/test_storage.py: 6 new generator storage tests
- scripts/check.sh: 216 tests, ruff clean, mypy clean

Decisions:
- update_draft_status(draft_id, status) deferred to feature 07 (dashboard)
- llm_usage cost tracking deferred to v2
- generate_content() picks highest relevance_score programmatically — no extra LLM call
- generate_from_draft() is an abstract method on BaseGenerator — every platform must implement it

Next:
- Run /plan-feature 06-pipeline — substack pipeline.py + master pipeline.py runner
- Feature 07 needs update_draft_status() storage helper (approve/reject/post)

Blockers:
- None
