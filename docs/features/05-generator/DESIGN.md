# Design: Generator

## Components

| File | Change | Responsibility |
|---|---|---|
| `src/core/schemas.py` | Update | Add `source`, `angle_used` to `BaseDraft`; change `status` default to `needs_review`; update valid values |
| `src/core/generator.py` | Update | Add `generate_from_draft()` as third abstract method |
| `src/core/storage.py` | Update | Add `setup_generator_db()`, `save_draft()`, `get_analyses_for_generation()` |
| `src/substack/generator.py` | Implement | `generate_comment()`, `generate_content()`, `generate_from_draft()`, `run_generator()`, `_slop_check()` |
| `tests/substack/test_generator.py` | New | Full test suite using `_MockLLMClient` — no live LLM calls |
| `tests/core/test_storage.py` | Extend | Tests for `save_draft`, `log_llm_usage`, `get_analyses_for_generation` |

---

## Data model

### `BaseDraft` schema changes (`src/core/schemas.py`)

```python
class BaseDraft(_Base):
    platform:         str
    type:             str            # comment | note
    content:          str
    source:           str = "pipeline"    # pipeline | user_draft  ← NEW
    angle_used:       str | None = None   # ← NEW (None for user_draft and trend notes)
    source_post_url:  str | None = None
    relevance_score:  float | None = None
    status:           str = "needs_review"   # was "pending" ← CHANGED
    created_at:       datetime = ...
```

**`status` valid values:** `needs_review | approved | posted | rejected`

### Internal LLM output models (defined in `src/substack/generator.py`)
These are `response_format` Pydantic models — never stored directly, only used to parse LLM output.

```python
class _CommentOutput(BaseModel):
    content: str      # the draft text
    angle_used: str   # which uncovered angle was addressed

class _NoteOutput(BaseModel):
    content: str      # the draft text
```

### `drafts` table (created by `setup_generator_db()`)

```sql
CREATE TABLE IF NOT EXISTS drafts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    platform        TEXT    NOT NULL,
    type            TEXT    NOT NULL,
    content         TEXT    NOT NULL,
    source          TEXT    NOT NULL DEFAULT 'pipeline',
    angle_used      TEXT,
    source_post_url TEXT,
    relevance_score REAL,
    status          TEXT    NOT NULL DEFAULT 'needs_review',
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    posted_at       TIMESTAMP
);
```

<!-- llm_usage table deferred to v2 — not part of feature 05 -->

---

## BaseGenerator interface (updated)

```python
class BaseGenerator(ABC):
    def __init__(self, voice: VoiceProfile, llm: LLMClient) -> None: ...

    @abstractmethod
    async def generate_comment(
        self, analysis: PostAnalysis, draft_type: str
    ) -> list[BaseDraft]: ...
    # draft_type: "comment" (from post) or "note" (from note)

    @abstractmethod
    async def generate_content(
        self, analyses: list[PostAnalysis]
    ) -> BaseDraft: ...
    # Picks highest relevance_score as seed; generates one trend note

    @abstractmethod
    async def generate_from_draft(
        self, rough_draft: str, keywords: list[str]
    ) -> BaseDraft: ...
    # Polishes user-supplied raw material; source="user_draft"
```

---

## SubstackGenerator specifics

### `generate_comment()` flow
```
for angle in analysis.uncovered_angles[:3]:
    prompt = _build_comment_prompt(analysis, angle, voice, draft_type)
    output: _CommentOutput = await llm.complete(prompt, _CommentOutput)
    if _slop_check(output.content, voice.avoid_phrases):
        output = await llm.complete(prompt, _CommentOutput)  # re-prompt once
    yield BaseDraft(type=draft_type, content=output.content, angle_used=output.angle_used, ...)
```

### `generate_content()` flow
```
seed = max(analyses, key=lambda a: a.relevance_score)
prompt = _build_trend_note_prompt(seed, voice)
output: _NoteOutput = await llm.complete(prompt, _NoteOutput)
if _slop_check(output.content, voice.avoid_phrases):
    output = await llm.complete(prompt, _NoteOutput)  # re-prompt once
return BaseDraft(type="note", source="pipeline", ...)
```

### `generate_from_draft()` flow
```
prompt = _build_polish_prompt(rough_draft, keywords, voice)
output: _NoteOutput = await llm.complete(prompt, _NoteOutput)
if _slop_check(output.content, voice.avoid_phrases):
    output = await llm.complete(prompt, _NoteOutput)  # re-prompt once
return BaseDraft(type="note", source="user_draft", angle_used=None, ...)
```

### `_slop_check(content: str, avoid_phrases: list[str]) -> bool`
Pure function. Returns `True` if any AI_SLOP phrase (case-insensitive) is found in `content`
or if `content` opens with any opener from the AI_SLOP list.
Defined in `src/substack/generator.py` — no I/O, fully testable.

### `run_generator()` orchestrator
```python
async def run_generator(platform: str = "substack") -> GeneratorResult:
    voice = load_voice_profile()       # raises if missing
    llm = default_llm_client()
    gen = SubstackGenerator(voice, llm)
    post_analyses, note_analyses = get_analyses_for_generation(platform)
    drafts = []
    for analysis in post_analyses:
        drafts += await gen.generate_comment(analysis, draft_type="comment")
    for analysis in note_analyses:
        drafts += await gen.generate_comment(analysis, draft_type="note")
    if post_analyses:
        drafts.append(await gen.generate_content(post_analyses))
    for draft in drafts:
        save_draft(draft)
    return GeneratorResult(drafts_saved=len(drafts))
```

---

## External services and cost

| Service | Call site | Model | Estimated cost per run |
|---|---|---|---|
| OpenAI | `generate_comment()` | gpt-4o | ~$0.01–0.03 per draft |
| OpenAI | `generate_content()` | gpt-4o | ~$0.01 per run |
| OpenAI | `generate_from_draft()` | gpt-4o | ~$0.01 on-demand |

No API Direct calls. No per-run cap — all usage tracked in `llm_usage`.

---

## Data flow

```
seen_posts (analysis_json, processed=1)
seen_notes (analysis_json, processed=1)
        │
        ▼
get_analyses_for_generation(platform)   ← storage.py
        │  post_analyses: list[PostAnalysis]
        │  note_analyses: list[PostAnalysis]
        ▼
SubstackGenerator.generate_comment()    ← one call per analysis
        │  list[BaseDraft] (type=comment or note)
        ▼
SubstackGenerator.generate_content()    ← once per run
        │  BaseDraft (type=note, source=pipeline)
        ▼
save_draft() × N                        ← storage.py → drafts table

─── on-demand (not part of pipeline run) ───────────────────────
user input: rough_draft + keywords
        │
        ▼
SubstackGenerator.generate_from_draft()
        │  BaseDraft (type=note, source=user_draft)
        ▼
save_draft()                            ← storage.py → drafts table
```

---

## Decisions

| Date | Choice | Reason |
|---|---|---|
| 2026-12-28 | Single `generate_comment()` for posts and notes | `PostAnalysis` is identical; `draft_type` param drives word count and DB `type` field |
| 2026-12-28 | `generate_from_draft()` abstract on `BaseGenerator` | Twitter/Reddit will also have "polish my rough idea" use case |
| 2026-12-28 | Trigger for `generate_from_draft()` deferred to feature 07 | Method is built and tested now; dashboard form comes with the UI |
| 2026-12-28 | `generate_content()` seed = `max(analyses, key=relevance_score)` | Programmatic; no extra LLM call; deterministic and testable |
| 2026-12-28 | All drafts `status=needs_review` at creation | User reviews every draft manually; no auto-approval |
| 2026-12-28 | `source` column added to `drafts` | Distinguishes pipeline-generated from user-seeded drafts for future voice profile training |
| 2026-12-28 | Re-prompt once on slop detection; store regardless | User reviews all drafts anyway; discarding silently loses work |
