# Spec: Generator
Status: draft

## Goal
Given `PostAnalysis` records and a cached `VoiceProfile`, produce voice-matched comment
and note drafts (1–3 per analysis, based on available angles), one trend note per run,
and polish user-supplied rough drafts into notes — all stored with `status=needs_review`
for manual review, editing, and approval.

## Out of scope
- Posting comments or notes automatically — drafts are always stored for manual review
- Generating replies to other people's comments
- Twitter/Reddit generation (later features extend BaseGenerator)
- Updating the voice profile from approved drafts (future feature — but `status=approved`
  is preserved correctly now so that feature can consume it)
- Building the review/approve dashboard UI and the trigger for `generate_from_draft()`
  (feature 07 — the method is built here, the UI form comes later)

## Data

### Reads
- `seen_posts.analysis_json` — `PostAnalysis` per post (produced by feature 04)
- `seen_notes.analysis_json` — `PostAnalysis` per note (produced by feature 04)
- `VoiceProfile` — loaded from cache; never rebuilt inline

### Writes
- `drafts` — one row per generated draft, `status=needs_review`

### New tables (created in feature 05)
`drafts` is described in architecture.md but not yet created. Feature 05 creates it.
`llm_usage` (cost tracking) is deferred to v2 — not part of this feature.

**`drafts`**
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK AUTOINCREMENT | |
| platform | TEXT NOT NULL | substack \| twitter \| reddit |
| type | TEXT NOT NULL | comment \| note |
| content | TEXT NOT NULL | final polished text |
| angle_used | TEXT | which uncovered angle was targeted (nullable for user-seeded drafts) |
| source_post_url | TEXT | nullable |
| relevance_score | REAL | nullable |
| source | TEXT NOT NULL | pipeline \| user_draft |
| status | TEXT NOT NULL DEFAULT 'needs_review' | see values below |
| created_at | TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP | |
| posted_at | TIMESTAMP | nullable |

**`drafts.status` valid values:**
| Value | Meaning |
|---|---|
| `needs_review` | Default for all generator output — awaiting manual review |
| `approved` | User approved in dashboard; future feature uses for voice profile training |
| `posted` | User manually posted |
| `rejected` | User discarded in dashboard |

**`llm_usage`**
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK AUTOINCREMENT | |
| model | TEXT NOT NULL | e.g. gpt-4o |
| module | TEXT NOT NULL | analyzer \| generator |
| prompt_tokens | INTEGER NOT NULL | |
| completion_tokens | INTEGER NOT NULL | |
| cost_usd | REAL NOT NULL | calculated at call time |
| called_at | TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP | |

## Generation methods

### Path 1 — `generate_comment(analysis: PostAnalysis) -> list[BaseDraft]`
Handles both posts (`type="comment"`) and notes (`type="note"`). The `draft_type` is
passed by the caller based on which table the analysis came from.

- Produces 1–3 drafts, one per distinct angle in `analysis.uncovered_angles`
- Not forced: if only one angle exists, produce one draft
- Comment drafts: `word_count` 80–300
- Note drafts: `word_count` 50–150
- Prompt: start mid-thought, argue or extend the angle, do not summarise, do not compliment
- Strips `avoid_phrases` from `VoiceProfile` and AI_SLOP list
- Re-prompts once if slop detected; stores with `needs_review` regardless (user reviews all)

### Path 2 — `generate_content(analyses: list[PostAnalysis]) -> BaseDraft`
Called once per run, after all comment/note generation is complete.

- Picks the `PostAnalysis` with the highest `relevance_score` as the seed (programmatic —
  no extra LLM call)
- Produces one Substack Note in the user's voice about the seed's `key_argument` topic
- Draft: `type="note"`, `word_count` 50–150, `source="pipeline"`
- Prompt: stake out your position on [key_argument topic]; do not summarise the post;
  write as if sharing your own view

### Path 3 — `generate_from_draft(rough_draft: str, keywords: list[str]) -> BaseDraft`
Abstract method on `BaseGenerator`; implemented by every platform generator.
Trigger (dashboard form or CLI flag) is deferred to feature 07 — the method is
built and tested in feature 05.

- Input: free-form rough draft text + list of keywords from the user
- Output: one polished `BaseDraft` in the user's voice, `source="user_draft"`
- Uses `VoiceProfile` to match tone, sentence length, avoid_phrases
- Draft: `type="note"`, `word_count` 50–150
- Prompt: "Polish this rough draft into a Substack Note in my voice. Use the keywords
  as the core ideas. Do not change my argument — only the language and structure."
- Same AI_SLOP strip pass as the other paths

## LLM model
- `gpt-4o` (Model.GENERATE) for all generation — quality over cost
- LLM usage tracking (`llm_usage` table) deferred to v2

## API calls per run
- Zero API Direct calls — generator only reads from SQLite and calls OpenAI

## Acceptance criteria

- [ ] Given a `PostAnalysis` with two uncovered angles, when `generate_comment()` runs,
      then two `BaseDraft` rows are stored in `drafts` with `status=needs_review`.

- [ ] Given a `PostAnalysis` with one uncovered angle, when `generate_comment()` runs,
      then exactly one draft is stored (not forced to 2–3).

- [ ] Given `draft_type="comment"`, when stored, then `word_count` is 80–300.

- [ ] Given `draft_type="note"`, when stored, then `word_count` is 50–150.

- [ ] Given a `VoiceProfile` with `avoid_phrases = ["game-changer", "leverage"]`,
      when the generator runs, then those words do not appear in any stored draft.

- [ ] Given any input, when the generator runs, then no draft contains a phrase from
      the AI_SLOP list (or is stored with `needs_review` after one re-prompt attempt).

- [ ] Given two runs on the same `PostAnalysis`, when `generate_comment()` runs,
      then drafts are detectably different (temperature > 0, seed not fixed).

- [ ] Given a list of `PostAnalysis` records, when `generate_content()` runs, then it
      picks the record with the highest `relevance_score` as the seed.

- [ ] Given a rough draft and keywords, when `generate_from_draft()` runs, then one
      polished `BaseDraft` is stored with `source="user_draft"` and `status=needs_review`.

- [ ] Given a rough draft that contains "game-changer", when `generate_from_draft()` runs,
      then the stored draft does not contain "game-changer".

- [ ] Given an OpenAI quota error on any call, when the generator runs, then it raises
      `QuotaExceededError` — no blank or partial draft is stored.

- [ ] Given a `VoiceProfile` that cannot be loaded, when the generator runs, then it
      raises immediately — never falls back to a default profile.

- [ ] Given all checks, when `bash scripts/check.sh` runs, then ruff, mypy, and pytest
      all pass with zero errors.

## Must never
- [ ] Platform generator calls OpenAI directly — must extend `BaseGenerator` and use `self.llm`
- [ ] Drafts stored without passing through the AI_SLOP strip check
- [ ] Free-text JSON parsed manually — structured outputs (Pydantic + `response_format`) only
- [ ] A draft is stored with any status other than `needs_review` at creation time
- [ ] A blank or partial draft is stored when the LLM fails
- [ ] A secret or API key appears in code, logs, or test fixtures
- [ ] A live API or LLM call is made during test runs
- [ ] `generate_content()` picks the seed theme via an extra LLM call — selection is
      programmatic (sort by `relevance_score` DESC, take index 0)
- [ ] `generate_from_draft()` changes the user's argument — only language and structure

## AI_SLOP list
Phrases that signal AI generation — strip before storing:

**Openers (must not open with):**
"Great post!", "Loved this!", "Fascinating read", "Insightful piece",
"Thank you for sharing", "This really resonated with me", "I completely agree",
"As an AI", "What a great"

**Filler (must not contain):**
"it's worth noting", "it's important to", "at the end of the day",
"in conclusion", "in summary", "to summarize", "needless to say"

**Buzzwords (must not contain):**
"game-changer", "leverage" (as verb), "ecosystem", "paradigm shift",
"unpack", "delve into", "dive deep", "nuanced", "robust", "innovative"

**Weak closers (must not end with):**
"What do you think?", "Would love to hear your thoughts",
"Let me know in the comments"
(A question is allowed only if `analysis.missing_angle` is itself a question.)

## Configuration
- No new env vars required. Uses existing `RUMBO_VOICE_PROFILE_PATH` and `RUMBO_LLM_PROVIDER`.

## Run order (documented here for feature 06 reference)
1. `generate_comment(analysis, draft_type="comment")` for each post `PostAnalysis`
2. `generate_comment(analysis, draft_type="note")` for each note `PostAnalysis`
3. `generate_content(analyses)` once, using all post analyses
4. `generate_from_draft()` — on-demand only, not part of the scheduled pipeline run

## Open questions
- None. All resolved 2026-12-28.
