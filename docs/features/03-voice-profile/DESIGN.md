# Design: Voice Profile

## Components

| File | Responsibility |
|---|---|
| `src/core/schemas.py` | Replace placeholder `VoiceProfile` with rich model; add `ToneAxes` |
| `src/core/storage.py` | Add `voice_profiles` DDL + `save_voice_profile()` + `get_voice_profile()` |
| `src/core/voice_profile.py` | Exceptions, `seed_default_voice_profile()`, `load_voice_profile()`, `build_voice_profile()` |
| `tests/core/test_voice_profile.py` | Full test coverage for voice_profile.py |
| `tests/core/test_storage.py` | Extend with voice_profiles table + CRUD tests |

## Data model

### ToneAxes (new nested model in schemas.py)
```python
class ToneAxes(_Base):
    formality:            Literal["low", "medium", "high"]
    humor:                Literal["low", "medium", "high"]
    sarcasm:              Literal["low", "medium", "high"]
    confidence:           Literal["low", "medium", "high"]
    emotional_expression: Literal["low", "medium", "high"]
```

### VoiceProfile (replaces current placeholder in schemas.py)
```python
class VoiceProfile(_Base):
    username:            str
    platform:            str
    personality_summary: str
    tone_axes:           ToneAxes
    sentence_style:      Literal["short_punchy", "medium_varied", "long_complex"]
    uses_lists:          Literal["rarely", "sometimes", "heavily"]
    hedging_level:       Literal["low", "medium", "high"]
    self_reference:      Literal["heavy_first_person", "moderate", "impersonal"]
    opening_pattern:     str
    closing_pattern:     str
    humor_style:         list[str]
    rhetorical_moves:    list[str]
    disagrees_as:        Literal["direct_and_blunt", "steelmans_first", "diplomatic"]
    reply_patterns:      list[str]
    natural_expressions: list[str]
    signature_phrases:   list[str]
    avoid_phrases:       list[str]
    topics_owned:        list[str]
    sample_quotes:       list[str]   # ≥2 must be comments/replies, not essays
    final_voice_test:    str
    extracted_at:        str         # ISO 8601
    source:              Literal["default_seed", "llm_extracted"]
```

### DB table: voice_profiles (add to storage.py)
```sql
CREATE TABLE IF NOT EXISTS voice_profiles (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER REFERENCES users(id),   -- NULL = shared default row
    platform     TEXT    NOT NULL,
    profile_json TEXT    NOT NULL,
    source       TEXT    NOT NULL,
    extracted_at TEXT    NOT NULL
);
```
One special row (`user_id = NULL`) holds the shared default, seeded once at `init_db()`.
User-specific rows use `user_id = <their id>`. Rebuild upserts the user's row only; the
default row is never modified after seeding.

### Storage functions (add to storage.py)
```python
def seed_default_voice_profile(profile: VoiceProfile) -> None: ...
    # INSERT OR IGNORE into voice_profiles with user_id=NULL — idempotent

def save_voice_profile(user_id: int, profile: VoiceProfile) -> None: ...
    # INSERT OR REPLACE for user_id=<their id>

def get_voice_profile(user_id: int, platform: str) -> VoiceProfile | None: ...
    # SELECT user's row; if None, SELECT default row (user_id IS NULL); return VoiceProfile or None
```

### Custom exceptions (in voice_profile.py)
```python
class VoiceProfileBuildError(Exception): ...   # LLM extraction failed
```

## External services and cost limits

| Service | Called when | Estimated cost |
|---|---|---|
| OpenAI GPT-4o | `--rebuild-voice` only | ~$0.03/run (20 posts × ~500 words compressed) |
| Substack API (`user_posts`) | `--rebuild-voice` only | ≤ 1 call (single paginated fetch) |

LLM is never called on a cache hit. No API calls during test runs.

## Data flow

### Path A — user has their own profile
```
load_voice_profile(user_id)
  → get_voice_profile(user_id, platform)
      → SELECT user's row → found
  → return user's VoiceProfile
```

### Path B — user has no profile (fall back to default)
```
load_voice_profile(user_id)
  → get_voice_profile(user_id, platform)
      → SELECT user's row → None
      → SELECT default row (user_id IS NULL) → found
  → return default VoiceProfile
```

### Path C — rebuild (--rebuild-voice flag)
```
build_voice_profile(user_id, username, platform)
  → fetch last 20 posts via user_posts(username)
  → compress post text (strip HTML, truncate)
  → call OpenAI GPT-4o with response_format=VoiceProfile
  → validate result (Pydantic parse)
  → save_voice_profile(user_id, result)   ← only on success; default row untouched
  → return VoiceProfile
  on failure → log error, raise VoiceProfileBuildError (existing profile preserved)
```

### Seeding (runs once at init_db)
```
init_db()
  → setup_voice_profile_db()
      → CREATE TABLE IF NOT EXISTS voice_profiles
      → seed_default_voice_profile(DEFAULT_VOICE_PROFILE)
          → INSERT OR IGNORE with user_id=NULL
```

## Decisions

| Date | Choice | Reason |
|---|---|---|
| 2026-12-27 | Default seed instead of extraction-only | User has no Substack posts yet; hand-crafted Reddit profile is higher quality |
| 2026-12-27 | Auto-seed on first call in load_voice_profile() | No user ever hits a dead end; default is always available |
| 2026-12-27 | 90-day TTL | Voice is stable over 6–12 months; 30 days is too aggressive per research |
| 2026-12-27 | user_id nullable on voice_profiles | NULL row = shared default; user rows use their id — no duplication of default per user |
| 2026-12-27 | No TTL or stale check | User owns when to rebuild; no automatic invalidation |
| 2026-12-27 | Preserve old profile on build failure | Partial overwrite is worse than keeping existing profile |
| 2026-12-27 | VoiceProfileBuildError only (no StaleError) | Stale concept removed; only failure during active rebuild needs an exception |
| 2026-12-27 | Replace schemas.py VoiceProfile placeholder | Current model has 9 flat fields; approved design requires 20+ structured fields |
