# Spec: Analyzer
Status: draft

## Goal
Given a trending post and its existing comments, produce a `PostAnalysis` that identifies
the angle missing from the conversation — the specific perspective the user could add
that would make a genuinely useful contribution.

## Out of scope
- Generating the actual comment text (that is feature 05)
- Scoring posts by viral potential
- Sentiment analysis of the post itself (only comments are analysed for coverage)

## Data
- Reads: post content + comments via `substack/api.py`
- Reads: `VoiceProfile` from cache (never rebuilds inline)
- Writes: `PostAnalysis` row to `seen_posts` table (marks post as processed, stores analysis)
- Never stores raw post content or comment text — only the derived analysis

## Acceptance criteria
- [ ] Given a post with 10 comments all praising the author's framework, when the analyzer
      runs, then `PostAnalysis.missing_angle` describes a concrete counter-perspective or
      an un-explored implication — not a summary of what was said.
- [ ] Given a post the user has already commented on (seen_posts.commented = true),
      when the analyzer runs, then it skips the post and returns None.
- [ ] Given a post with 0 comments, when the analyzer runs, then it still produces a
      `PostAnalysis` (angle = "first to respond, open the conversation").
- [ ] Given a post where every comment already covers the user's known voice angles,
      when the analyzer runs, then `PostAnalysis.relevance_score < 0.4` and the pipeline
      skips it.
- [ ] Given an LLM quota error, when the analyzer runs, then it raises and the pipeline
      logs it — it never silently returns a blank analysis.

## Must never
- [ ] LLM is called from api.py, discovery.py, or storage.py
- [ ] The analyzer rebuilds the voice profile inline — it must read from cache only
- [ ] Raw post text or comment text is stored in the DB
- [ ] The missing_angle is a generic observation ("interesting perspective") — it must
      name a specific claim or question not yet raised in the comments
- [ ] Existing comments are ignored — gap detection requires fetching them first

## Strategy notes (carry into DESIGN.md when planning)
Gap detection prompt should:
1. List the main claims/stances in the existing comments (compressed, not quoted)
2. Ask: "Given this voice profile, what angle has NOT been raised that would add value?"
3. Return structured output: missing_angle (str), coverage_summary (str), relevance_score (float 0-1)
The LLM must never see the raw API key, the user's email, or full comment threads —
only the compressed coverage list and the voice profile summary.

## Open questions (answer before approval)
- How many comments to fetch per post before analysis? (quota cost: 1 call/post)
- Relevance threshold to use in pipeline — 0.4 or configurable?
