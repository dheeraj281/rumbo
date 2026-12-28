# Tasks: Generator

- [x] 1. Storage helpers — `setup_generator_db()` (creates `drafts` table),
         `save_draft()`, `get_analyses_for_generation()`
         (`llm_usage` table deferred to v2)
         | files: `src/core/storage.py`
         | proof: `uv run pytest tests/core/test_storage.py -k "draft or analyses" -v`

- [x] 2. Schema updates — Add `source`, `angle_used` to `BaseDraft`; change `status` default
         to `needs_review`; fixed `datetime.utcnow()` → `datetime.now(UTC)`
         | files: `src/core/schemas.py`
         | proof: `uv run pytest tests/core/test_schemas.py -v`

- [x] 3. `BaseGenerator` update — Add `generate_from_draft(rough_draft, keywords)` as
         third abstract method; updated `generate_comment()` with `draft_type` param;
         updated `generate_content()` to accept `list[PostAnalysis]`
         | files: `src/core/generator.py`
         | proof: `uv run mypy src/core/generator.py`

- [x] 4. `_slop_check()` pure helper — case-insensitive match against AI_SLOP list and
         `voice.avoid_phrases`; returns `True` if any phrase found
         | files: `src/substack/generator.py`
         | proof: `uv run pytest tests/substack/test_generator.py::test_slop_check -v`

- [x] 5. `SubstackGenerator.generate_comment()` — builds prompt per angle, calls LLM,
         re-prompts once on slop, returns `list[BaseDraft]`; handles both `draft_type="comment"`
         (80–300 words) and `draft_type="note"` (50–150 words)
         | files: `src/substack/generator.py`
         | proof: `uv run pytest tests/substack/test_generator.py::test_generate_comment -v`

- [x] 6. `SubstackGenerator.generate_content()` — picks highest `relevance_score` from
         `analyses`, builds trend note prompt, calls LLM, re-prompts once on slop,
         returns one `BaseDraft`
         | files: `src/substack/generator.py`
         | proof: `uv run pytest tests/substack/test_generator.py::test_generate_content -v`

- [x] 7. `SubstackGenerator.generate_from_draft()` — builds polish prompt from rough draft
         + keywords + voice profile, calls LLM, re-prompts once on slop,
         returns one `BaseDraft` with `source="user_draft"`
         | files: `src/substack/generator.py`
         | proof: `uv run pytest tests/substack/test_generator.py::test_generate_from_draft -v`

- [x] 8. `run_generator()` orchestrator — loads voice + LLM client, reads analyses via
         `get_analyses_for_generation()`, calls all three generation paths in order,
         saves drafts; raises `QuotaExceededError` on LLM failure
         | files: `src/substack/generator.py`
         | proof: `uv run pytest tests/substack/test_generator.py::test_run_generator -v`

- [x] 9. Prompt quality improvements (identified post-implementation)
         - `_voice_summary()`: add sentence_style, sample_quotes, tone_axes, opening/closing patterns
         - `generate_comment()` user message: add `body_summary` from PostAnalysis
         - `update_draft_status()` storage helper deferred to feature 07 (dashboard)
         | files: `src/substack/generator.py`
         | proof: `bash scripts/check.sh`

- [x] 10. Full check pass — 216 tests, ruff clean, mypy clean
           | files: all modified
           | proof: `bash scripts/check.sh`
