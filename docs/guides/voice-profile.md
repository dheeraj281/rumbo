# Guide: Voice Profile

Fill in detail as feature 03 is built. This captures the intent so it isn't lost.

## Purpose
The voice profile is what makes generated comments sound like the user, not like an LLM.
It is extracted once from the user's existing writing and cached. The generator never
re-derives it inline — it reads the cached artifact only.

## What Gets Extracted
From the user's existing Substack posts and/or notes:

| Field | What it captures |
|---|---|
| `tone` | 2-3 adjectives that describe the writing style (e.g. "direct, curious, slightly contrarian") |
| `avg_sentence_length` | short / medium / long — guides sentence construction |
| `rhetorical_patterns` | does the user ask questions? use analogies? lead with data? |
| `avoid_phrases` | words/phrases the user never uses (e.g. never uses "leverage" as verb) |
| `signature_phrases` | phrases the user uses often that feel authentic |
| `topics_owned` | subject areas where the user has demonstrated expertise |
| `sample_quotes` | 3-5 verbatim sentences that best represent the voice — used as few-shot examples |

## Extraction Approach
1. Fetch user's last N posts via `user_posts()` (N = configurable, default 20)
2. Send compressed post text to LLM with prompt: "Extract voice profile from these writing samples"
3. Return structured `VoiceProfile` via `response_format` (never free-text JSON)
4. Store in `voice_profiles` table with `extracted_at` timestamp
5. `--rebuild-voice` flag forces re-extraction even if cache is fresh

## Cache Strategy
- TTL: 30 days (voice doesn't change quickly)
- On cache miss or `--rebuild-voice`: re-extract and overwrite
- Analyzer and generator always check cache first; never rebuild inline
- If cache is empty on first run, pipeline blocks until profile is built

## Schema Reference
See `src/core/schemas.py` → `VoiceProfile` for the Pydantic model.
DB table definition: `docs/guides/architecture.md` → Database Schema section.
