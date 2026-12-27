# Spec: Voice Profile
Status: draft

## Goal
Provide a cached `VoiceProfile` artifact — seeded from a hand-crafted default on first run,
optionally replaced by LLM extraction when Substack posts exist — so that every downstream
generator reads one consistent voice profile without ever rebuilding it inline.

## Out of scope
- Generating comments or notes (generator phase, feature 05)
- Analyzing discovered posts for content gaps (analyzer phase, feature 04)
- A UI for editing or reviewing the voice profile (dashboard feature 07)
- Multi-user voice profiles — only one active profile per platform at a time
- Sentiment or topic analysis of the user's writing (optional enrichment, not this feature)
- Twitter or Reddit profile extraction

## Data

### Inputs (read)
- `voice_profiles` DB table — cached profile rows
- `--rebuild-voice` CLI flag — forces LLM re-extraction
- Last N Substack posts via `user_posts()` — only during LLM extraction path (N configurable, default 20)

### Outputs (created / upserted)
- `voice_profiles` DB table — one active row per platform; overwritten on rebuild

### Schema: voice_profiles
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PRIMARY KEY | autoincrement |
| user_id | INTEGER | FK → users.id; NULL for the shared default row |
| platform | TEXT NOT NULL | e.g. `substack`, `reddit` |
| profile_json | TEXT NOT NULL | serialised VoiceProfile |
| source | TEXT NOT NULL | `default_seed` or `llm_extracted` |
| extracted_at | TEXT NOT NULL | ISO 8601 timestamp |

One special row with `user_id = NULL` holds the default profile, seeded once at `init_db()`.
User-specific rows have `user_id = <their id>`. `load_voice_profile(user_id)` returns the
user's row if it exists, otherwise falls back to the default row.

### Retention
- One row per platform is kept. A rebuild overwrites the existing row; nothing is archived.
- Raw post content fetched for LLM extraction is never persisted — only the extracted profile is stored.

## Acceptance criteria

- [ ] Given a fresh DB, when `init_db()` is called, then one default profile row is inserted
      with `user_id = NULL` and `source = "default_seed"` — seeded once, never duplicated.

- [ ] Given a user with no user-specific `voice_profiles` row, when `load_voice_profile(user_id)`
      is called, then the shared default profile (`user_id = NULL`) is returned — no error raised,
      no LLM call made, no new row created.

- [ ] Given a user with their own `voice_profiles` row, when `load_voice_profile(user_id)` is
      called, then the user-specific profile is returned (default is not used).

- [ ] Given `--rebuild-voice` is passed, when the pipeline runs, then `build_voice_profile(user_id)`
      fetches the last 20 posts via `user_posts()`, sends compressed text to GPT-4o with
      `response_format=VoiceProfile`, and upserts the user's row with `source = "llm_extracted"`.

- [ ] Given `--rebuild-voice` is passed and the OpenAI call fails (timeout, quota, 5xx), when
      the pipeline runs, then the existing profile is preserved, the error is logged, and
      `VoiceProfileBuildError` is raised — no silent partial overwrite.

- [ ] Given a user with their own profile, when `--rebuild-voice` is passed, then the user's
      row is overwritten — the shared default row (`user_id = NULL`) is never modified.

- [ ] Given the analyzer or generator calls `load_voice_profile(user_id)`, then it receives
      a profile without triggering any LLM call.

- [ ] Given all checks, when `bash scripts/check.sh` is run, then ruff, mypy, and pytest all
      pass with zero errors.

## Must never
- [ ] A secret or API key appears in code, logs, or test fixtures
- [ ] A live API call is made during test runs
- [ ] Raw post content fetched for extraction is persisted to the DB or disk
- [ ] The LLM is called when a valid cached profile exists (within 90-day TTL)
- [ ] The default profile row is duplicated per user — it is seeded once at init_db() with user_id=NULL and shared
- [ ] An in-progress rebuild overwrites the existing profile before the new one is fully validated
- [ ] The voice profile is rebuilt inline from the analyzer or generator — that is `voice_profile.py`'s responsibility only

## Open questions
- None — all resolved in pre-spec discussion on 2026-12-27.
