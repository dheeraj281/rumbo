"""
APScheduler runner — triggers pipeline.py on a configurable schedule.

Default: twice daily (06:00 and 18:00 UTC).
Prevents overlapping runs with a job lock.

Design: docs/features/08-scheduler/DESIGN.md
"""

from __future__ import annotations

# TODO: implement in feature 08-scheduler
