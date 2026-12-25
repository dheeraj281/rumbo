# Spec: Generator
Status: draft

## Goal
Given a `PostAnalysis` and a cached `VoiceProfile`, produce a comment draft that:
- occupies the missing angle identified by the analyzer
- sounds like the user wrote it (voice-matched)
- passes a "would I be embarrassed if someone knew AI wrote this?" test

## Out of scope
- Posting comments automatically — drafts are always stored for manual review
- Generating replies to other people's comments
- Twitter/Reddit generation (later features extend BaseGenerator)

## Data
- Reads: `PostAnalysis` from seen_posts, `VoiceProfile` from cache
- Writes: one `BaseDraft` row per generated comment (status = pending)
- Never modifies the VoiceProfile during generation

## Acceptance criteria
- [ ] Given a PostAnalysis with missing_angle = "no one challenged the cost assumption",
      when the generator runs, then the draft directly engages that angle — it does not
      open with a compliment or restate what the post said.
- [ ] Given a VoiceProfile with avoid_phrases = ["game-changer", "leverage"],
      when the generator runs, then those words do not appear in any draft.
- [ ] Given any input, when the generator runs, then the draft contains no phrases from
      the AI_SLOP list (see must-never below).
- [ ] Given a Substack comment draft, when stored, then word count is 80–300.
- [ ] Given a Substack note draft, when stored, then word count is 50–150.
- [ ] Given an OpenAI quota error, when the generator runs, then it raises — never
      returns a blank or partial draft.
- [ ] Given two runs on the same PostAnalysis, when the generator runs, then the second
      draft is detectably different (temperature > 0, seed not fixed).

## Must never
- [ ] Platform generator calls OpenAI directly — must extend BaseGenerator and use self.llm
- [ ] Drafts stored without stripping AI clichés (see AI_SLOP list below)
- [ ] Free-text JSON parsed manually — structured outputs (Pydantic + response_format) only
- [ ] Draft opens with: "Great post", "Loved this", "Fascinating", "Insightful", "Thank you
      for sharing", "As an AI", "I completely agree", "This really resonated"
- [ ] Draft contains: "dive deep", "game-changer", "leverage", "ecosystem", "paradigm",
      "unpack", "delve", "it's worth noting", "at the end of the day", "in conclusion"
- [ ] Draft ends with a question that exists only to seem engaging (e.g. "What do you think?")
      — a question is only allowed if the PostAnalysis missing_angle is a genuine question

## AI_SLOP list (maintain and expand in DESIGN.md)
Phrases that signal AI generation and must be stripped before storing a draft:
- Openers: "Great post!", "Loved this!", "Fascinating read", "Insightful piece",
  "Thank you for sharing", "This really resonated with me"
- Filler: "it's worth noting", "it's important to", "at the end of the day",
  "in conclusion", "in summary", "to summarize"
- Buzzwords: "game-changer", "leverage (as verb)", "ecosystem", "paradigm shift",
  "unpack", "delve into", "dive deep", "nuanced", "robust"
- Weak closers: "What do you think?", "Would love to hear your thoughts",
  "Let me know in the comments"

## Strategy notes (carry into DESIGN.md when planning)
Generation prompt should:
1. Give the LLM the missing_angle from PostAnalysis, the post's core claim (1-2 sentences),
   and the VoiceProfile summary (tone, sentence length, avoid_phrases)
2. Instruct: "Write a comment that argues or extends the missing_angle. Do not summarise
   the post. Do not compliment the author. Start mid-thought, not with a greeting."
3. Post-generation: run a strip pass that checks the draft against AI_SLOP list and rejects
   if any phrase is found (re-prompt once, then mark draft as needs_review if still present)
4. Use GPT-4o (Model.GENERATE) not GPT-4o-mini — quality matters more than cost here

## Open questions (answer before approval)
- Should we generate 1 draft or 2-3 alternatives per post for the user to choose from?
- Strip pass: re-prompt once on slop detection, or flag and store anyway with a warning?
