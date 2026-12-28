# Design: Analyzer

## Components

| File | Responsibility |
|---|---|
| `src/substack/analyzer.py` | Main module — `analyze_post()`, `analyze_note()`, `run_analyzer()` |
| `src/core/storage.py` | Schema migration + storage reads/writes for analysis (new functions) |
| `src/core/schemas.py` | `PostAnalysis` — updated with `body_text` and `body_summary` |
| `src/core/voice_profile.py` | `load_voice_profile()` — already exists, injected at run time |
| `src/substack/api.py` | `post_details()`, `post_comments()`, `note_details()` — already exist |

## Data model

### PostAnalysis (src/core/schemas.py — updated)
```python
class PostAnalysis(_Base):
    post_url:         str
    post_title:       str           # first 80 chars of note body for notes
    body_text:        str           # raw body from post_details / note body
    body_summary:     str           # LLM-generated summary of the content
    key_argument:     str           # central claim the post/note is making
    uncovered_angles: list[str]     # gaps not covered by existing comments/replies
    best_angle:       str           # single best angle for this user
    relevance_score:  float         # 0.0–1.0
```

### Schema changes
`analysis_json TEXT` added directly to `CREATE TABLE` in `init_db()` — no migration needed
(no production data exists yet).
`analysis_json` is NULL when a post/note was skipped (paywalled, API error, already seen).

## External services and cost

| Call | Endpoint / Model | Cost | Condition |
|---|---|---|---|
| Post body | `post_details(post_id)` | $0.001/req | `is_paid = 0` only |
| Post comments | `post_comments(post_id, sort_by="relevance")` | $0.003/req | `is_paid = 0` only |
| Note replies | `note_details(note_id)` | $0.001/req | always |
| Gap detection | GPT-4o (json_object mode) | ~$0.006/post, ~$0.004/note | non-skipped items |

Typical run (10 posts, 10 notes, 20% paywalled):
- API Direct: ~$0.03
- OpenAI: ~$0.09
- Total: ~$0.12/run

## Data flow

### Posts
```
discovered_posts (processed=0)          ← dedup already done by discovery via seen_posts
  → skip if is_paid = 1  (mark processed, NULL analysis)
  → post_details(post_id) → SubstackPostDetail.body_text
  → post_comments(post_id, sort_by="relevance") → list[PostComment]
  → _compress_comments(comments) → str  (stances only, no raw quotes)
  → _build_post_prompt(title, body_text, compressed, voice_profile) → str
  → llm_client.complete_json(system, user, tier=ModelTier.CLASSIFY)
  → _parse_analysis(response_json) → PostAnalysis
  → storage.upsert_seen_post_analysis(post_id, analysis)
  → storage.mark_post_processed(post_id)
```

### Notes
```
discovered_notes (processed=0)          ← dedup already done by discovery via seen_notes
  → note_details(note_id) → NoteDetailsResult.replies[]
  → _compress_replies(replies) → str
  → _build_note_prompt(body, compressed_replies, voice_profile) → str
  → llm_client.complete_json(system, user, tier=ModelTier.CLASSIFY)
  → _parse_analysis(response_json, url=note_url, title=body[:80]) → PostAnalysis
  → storage.upsert_seen_note_analysis(note_id, analysis)
  → storage.mark_note_processed(note_id)
```

## LLM prompt structure

The prompt sends the LLM three things, in compressed form:
1. **Post/note content** — title + body_text (truncated to 2000 chars if long)
2. **Coverage list** — one bullet per comment/reply stance (no raw text, no author names)
3. **Voice profile summary** — `personality_summary`, `topics_owned`, `rhetorical_moves`, `disagrees_as`

Requested JSON output:
```json
{
  "key_argument": "...",
  "uncovered_angles": ["...", "..."],
  "best_angle": "...",
  "relevance_score": 0.0
}
```

The system prompt instructs: `best_angle` must name a specific claim or question not yet raised;
it must never be a generic observation. `relevance_score` reflects gap size × voice fit.

## New storage functions (src/core/storage.py)

```python
def migrate_analysis_columns() -> None: ...
    # ALTER TABLE seen_posts ADD COLUMN analysis_json TEXT (no-op if exists)
    # ALTER TABLE seen_notes ADD COLUMN analysis_json TEXT (no-op if exists)

def get_unprocessed_posts() -> list[dict[str, Any]]: ...
    # SELECT * FROM discovered_posts WHERE processed = 0

def get_unprocessed_notes() -> list[dict[str, Any]]: ...
    # SELECT * FROM discovered_notes WHERE processed = 0

def upsert_seen_post_analysis(post_id: str, platform: str, analysis_json: str | None) -> None: ...
    # INSERT OR REPLACE INTO seen_posts (post_id, platform, seen_at, analysis_json)

def upsert_seen_note_analysis(note_id: str, platform: str, analysis_json: str | None) -> None: ...
    # INSERT OR REPLACE INTO seen_notes (note_id, platform, seen_at, analysis_json)

def mark_post_processed(post_id: str) -> None: ...
    # UPDATE discovered_posts SET processed = 1 WHERE post_id = ?

def mark_note_processed(note_id: str) -> None: ...
    # UPDATE discovered_notes SET processed = 1 WHERE note_id = ?
```

## Decisions

| Date | Choice | Reason |
|---|---|---|
| 2026-12-27 | Skip `post_details()` for paywalled posts | `is_paid` already stored; truncated preview not useful for analysis |
| 2026-12-27 | Extend `seen_posts`/`seen_notes` with `analysis_json` | Keeps dedup + analysis in one place; avoids a separate `post_analyses` table |
| 2026-12-27 | Notes in feature 04 scope | `note_details()` already typed; body already stored; NoteAnalysis schema deferred |
| 2026-12-27 | `RUMBO_RELEVANCE_THRESHOLD` env var (default 0.4) | Tune without code change; generator reads threshold too |
| 2026-12-27 | GPT-4o `json_object` mode | Structured output avoids parse failures; same pattern as voice profile feature |
| 2026-12-28 | `LLMClient` ABC replaces direct `AsyncOpenAI` | Single point to swap provider: `RUMBO_LLM_PROVIDER=openai\|anthropic`; `GPTClient`/`ClaudeClient` extend `LLMClient`; model override via `RUMBO_MODEL_GENERATE`/`RUMBO_MODEL_CLASSIFY`; `default_llm_client()` in `src/core/llm.py` creates the instance |
| 2026-12-28 | `ModelTier.CLASSIFY` (gpt-4o-mini) for analyzer | Analyzer does classification (relevance scoring, gap detection), not generation; aligns with architecture.md cost guidance; generator will use `ModelTier.GENERATE` |
| 2026-12-28 | Removed `already_seen` filter from `run_analyzer` | `get_unprocessed_posts()` returns `discovered_posts WHERE processed=0`; discovery already deduplicates via `seen_posts`; the extra check was redundant and caused all posts to be skipped |
| 2026-12-28 | `LLMClient` injected as parameter, created once in `run_analyzer` | Testability and cost — one client per pipeline run, not one per post/note |
