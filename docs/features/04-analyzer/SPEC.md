# Spec: Analyzer
Status: draft

## Goal
For each unprocessed discovered post and note, fetch the existing conversation (comments or
replies), identify the angle missing from that conversation given the user's voice profile,
and store a `PostAnalysis` for the generator to consume.

## Out of scope
- Generating the actual comment or reply text (feature 05)
- Scoring posts by viral potential or engagement quality
- Sentiment analysis on posts or notes
- Rebuilding the voice profile inline — read from cache only
- Fetching full post body for paywalled posts — skip them entirely
- Any UI for reviewing analyses (feature 07)

## Data

### Reads
- `discovered_posts` — rows where `processed = 0`
- `discovered_notes` — rows where `processed = 0`
- `seen_posts` — to skip posts already commented on
- `seen_notes` — to skip notes already replied to
- `VoiceProfile` — loaded from cache (`src/substack/voice_profile.json` or `RUMBO_VOICE_PROFILE_PATH`)

### Writes
- `seen_posts` — upserted with `analysis_json` (the serialised `PostAnalysis`)
- `seen_notes` — upserted with `analysis_json`
- `discovered_posts.processed` — set to `1` after processing (skip or analyse)
- `discovered_notes.processed` — set to `1` after processing (skip or analyse)

### Schema changes
Extend `seen_posts`:
| Column | Type | Notes |
|---|---|---|
| post_id | TEXT PRIMARY KEY | existing |
| platform | TEXT | existing |
| seen_at | TEXT | existing |
| analysis_json | TEXT | nullable — JSON-serialised PostAnalysis; NULL if skipped |

Extend `seen_notes`:
| Column | Type | Notes |
|---|---|---|
| note_id | TEXT PRIMARY KEY | existing |
| platform | TEXT | existing |
| seen_at | TEXT | existing |
| analysis_json | TEXT | nullable — JSON-serialised PostAnalysis; NULL if skipped |

### Retention
`analysis_json` is retained until the generator consumes it and produces a draft.

## API calls per run

| Content type | Endpoint | Condition |
|---|---|---|
| Post | `post_details(post_id)` | `is_paid = 0` only |
| Post | `post_comments(post_id, sort_by="relevance")` | `is_paid = 0` only |
| Note | `note_details(note_id)` | always (body already stored) |

## LLM calls per run
- 1 call per non-paywalled post that is not already in `seen_posts`
- 1 call per note that is not already in `seen_notes`

## Acceptance criteria

- [ ] Given a non-paywalled discovered post not in `seen_posts`, when the analyzer runs,
      then `post_details()` and `post_comments()` are called, the LLM produces a
      `PostAnalysis`, and the row is upserted into `seen_posts` with `analysis_json` set.

- [ ] Given a discovered post where `is_paid = 1`, when the analyzer runs, then it is
      skipped (no API calls, no LLM call), `discovered_posts.processed` is set to 1, and
      `seen_posts.analysis_json` is NULL.

- [ ] Given a discovered post already in `seen_posts`, when the analyzer runs, then it
      is skipped entirely with 0 API calls and 0 LLM calls.

- [ ] Given a discovered note not in `seen_notes`, when the analyzer runs, then
      `note_details()` is called (body already stored), the LLM produces a `PostAnalysis`,
      and the row is upserted into `seen_notes` with `analysis_json` set.

- [ ] Given a `PostAnalysis` where `relevance_score < RUMBO_RELEVANCE_THRESHOLD` (default 0.4),
      when the analyzer runs, then the analysis IS stored (generator decides what to do with it)
      and `discovered_posts.processed` is set to 1.

- [ ] Given an LLM quota error on any post or note, when the analyzer runs, then it
      raises `QuotaExceededError`, the pipeline logs it, and no blank or partial analysis
      is stored.

- [ ] Given an API error (timeout, 5xx) fetching post details or comments, when the
      analyzer runs, then that post is skipped, the error is logged, `processed` is set
      to 1, and all remaining posts continue processing.

- [ ] Given a voice profile that cannot be loaded, when the analyzer runs, then it
      raises immediately — it never falls back to a default profile for LLM analysis.

- [ ] Given all checks, when `bash scripts/check.sh` runs, then ruff, mypy, and pytest
      all pass with zero errors.

## Must never
- [ ] A secret or API key appears in code, logs, or test fixtures
- [ ] A live API or LLM call is made during test runs
- [ ] The analyzer rebuilds the voice profile inline — it must read from cache only
- [ ] Raw post body or comment text is stored in the DB — only the derived `PostAnalysis` JSON
- [ ] The LLM is called from `api.py`, `discovery.py`, or `storage.py`
- [ ] A paywalled post (`is_paid = 1`) triggers any API or LLM call
- [ ] A blank or placeholder `PostAnalysis` is stored when the LLM fails

## Configuration
- `RUMBO_RELEVANCE_THRESHOLD` — float, default `0.4`. Posts/notes below this score are
  stored but flagged for the generator to skip.
- `RUMBO_VOICE_PROFILE_PATH` — existing, path to voice profile JSON.

## Open questions
- None — resolved in pre-spec discussion on 2026-12-27.
