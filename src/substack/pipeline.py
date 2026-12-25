"""
Substack pipeline — pure orchestrator.

Wires together: discovery → analyzer → generator → storage.
Contains no logic. All decisions happen in the modules it calls.

Per-run quota cap enforced at the top of run().
Halts immediately on QuotaExceededError or AuthError.

Design: docs/features/06-pipeline/DESIGN.md
Standard: docs/guides/pipeline.md
"""

from __future__ import annotations

# TODO: implement in feature 06-pipeline
