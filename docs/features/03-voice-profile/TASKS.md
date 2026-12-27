# Tasks: Voice Profile

Tasks are in strict dependency order. Do not start a task until all prior tasks pass `scripts/check.sh`.
Every task includes writing tests. A task is done only when its tests pass and `scripts/check.sh` is green.

> **Design pivot:** Originally DB-backed. Changed to file-based JSON (`src/substack/voice_profile.json`)
> for single-user experimentation. Tasks 2 (storage DDL) and the per-user load path were dropped.

---

- [x] 1. Schema: replace `VoiceProfile` placeholder in `src/core/schemas.py`; add `ToneAxes`
       Add `ToneAxes` nested model with 5 Literal fields (formality, humor, sarcasm,
       confidence, emotional_expression — each "low"/"medium"/"high").
       Replace placeholder with rich `VoiceProfile` matching DESIGN.md data model (20+ fields).
       | files: `src/core/schemas.py`, `tests/core/test_schemas.py`
       | proof: `bash scripts/check.sh` ✅ 138 passed

- [x] 2. Voice profile module: exception + `DEFAULT_VOICE_PROFILE` + `load_voice_profile()`
       In `src/core/voice_profile.py`:
         Add `VoiceProfileBuildError(Exception)`.
         Add `DEFAULT_VOICE_PROFILE` — hand-crafted Reddit seed (all fields populated).
         Add `load_voice_profile() -> VoiceProfile` — reads `src/substack/voice_profile.json`;
           writes default on first run if file missing; no LLM calls.
         Add `_write_profile(profile)` — writes JSON to configured path.
       | files: `src/core/voice_profile.py`, `tests/core/test_voice_profile.py`
       | proof: `bash scripts/check.sh` ✅ 138 passed

- [x] 3. Voice profile module: `build_voice_profile()` (LLM extraction path)
       Add `build_voice_profile(username, platform, *, openai_client) -> VoiceProfile`:
         - Fetch last N posts via `api.user_posts(username)` (N via VOICE_SAMPLE_SIZE, default 20)
         - Compress: strip HTML, concatenate, truncate to 20k chars
         - Call GPT-4o with structured output → `VoiceProfile`
         - Overwrite file only after successful validation
         - On any exception: raise `VoiceProfileBuildError`; existing file preserved via backup
       | files: `src/core/voice_profile.py`, `tests/core/test_voice_profile.py`
       | proof: `bash scripts/check.sh` ✅ 138 passed

- [x] 4. Seed file: create `src/substack/voice_profile.json`
       Full Reddit voice profile for u/Strange_Net_273 as default seed JSON.
       Profile path configurable via `RUMBO_VOICE_PROFILE_PATH` env var.
       | files: `src/substack/voice_profile.json`, `src/core/voice_profile.py` (default path)
       | proof: `bash scripts/check.sh` ✅ 138 passed

- [x] 5. Full acceptance check: all SPEC criteria covered by passing tests
       All 13 voice profile tests + 8 schema tests pass. Key criteria covered:
         - Missing file → default written and returned
         - Existing file → read and returned; no LLM call
         - `--rebuild-voice` path: happy path, OpenAI failure preserves file, posts cap at sample size
         - `source` field, `avoid_phrases`, `sample_quotes` on DEFAULT_VOICE_PROFILE validated
       | proof: `bash scripts/check.sh` ✅ 138 passed, ruff clean, mypy clean
