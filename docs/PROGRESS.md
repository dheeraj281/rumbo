Active feature: 04-analyzer
Status: complete — all 6 tasks done, scripts/check.sh passes (188 tests), security review clean

Done:
- storage.py: get_unprocessed_posts/notes, upsert_seen_post/note_analysis, mark_post/note_processed
- schemas.py: PostAnalysis extended with body_text and body_summary fields
- analyzer.py: _compress_comments, _compress_replies, _build_post/note_prompt, _parse_analysis
- analyzer.py: analyze_post() — fetches post_details + post_comments, calls LLM, skips paywalled
- analyzer.py: analyze_note() — fetches note_details for replies, calls LLM
- analyzer.py: run_analyzer() — processes all unprocessed posts+notes, marks each processed
- llm.py: LLMClient ABC + GPTClient + ClaudeClient + default_llm_client()
- tests/substack/test_analyzer.py: 40 tests (all passing) using _MockLLMClient test double
- tests/core/test_storage.py: 10 new tests for analyzer storage functions

Decisions:
- LLMClient ABC replaces direct AsyncOpenAI; switch provider via RUMBO_LLM_PROVIDER env var
- ModelTier.CLASSIFY (gpt-4o-mini) for analyzer — classification not generation
- Removed broken already_seen filter from run_analyzer; get_unprocessed_posts(processed=0) is enough
- LLMClient injected as param, created once in run_analyzer (not per post/note)

Next:
- Feature 05-Generator: SubstackGenerator(BaseGenerator) in src/substack/generator.py
- Run /plan-feature for 05-generator before writing any code
- BaseGenerator stub already exists in src/core/generator.py (see architecture.md)

Blockers:
- None
