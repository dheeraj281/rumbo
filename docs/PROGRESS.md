Active feature: 04-analyzer
Status: not started — Feature 03 complete, ready to plan Feature 04

Done:
- src/core/schemas.py — ToneAxes + rich VoiceProfile model (20+ fields, Literal types)
- src/core/voice_profile.py — load_voice_profile(), build_voice_profile(), DEFAULT_VOICE_PROFILE
- src/substack/voice_profile.json — Reddit seed profile for u/Strange_Net_273
- tests/core/test_schemas.py — 8 schema tests
- tests/core/test_voice_profile.py — 13 voice profile tests
- All checks pass: 138 passed, ruff clean, mypy clean

Decisions:
- File-based JSON instead of DB for voice profile — solo-user experimentation; simpler to swap
- Default path: src/substack/voice_profile.json (overridable via RUMBO_VOICE_PROFILE_PATH)
- OpenAI client injected as param in build_voice_profile() for testability (no LLMClient stub yet)
- No TTL / auto-rebuild — user controls when to run --rebuild-voice

Next:
- Run /plan-feature for Feature 04 (Analyzer) — reads discovered posts against voice profile,
  detects comment/note opportunities, scores them
- Before starting: read docs/ROADMAP.md to confirm feature 04 folder name and scope

Blockers:
- None
