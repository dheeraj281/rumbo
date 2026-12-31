"""
APScheduler-backed job scheduler for Rumbo.

APScheduler runs in-memory (no SQLite jobstore). The scheduler_jobs table
in the app DB is the source of truth. On startup, all enabled jobs are
re-registered from the DB.
"""

from __future__ import annotations

import logging
import os
import re
from datetime import UTC, datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from src.core import storage
from src.substack.pipeline import run_pipeline

_log = logging.getLogger(__name__)

_TZ: str = os.environ.get("RUMBO_TIMEZONE", "Asia/Kolkata")

_DOW_MAP: dict[str, str] = {
    "0": "sun", "7": "sun",
    "1": "mon", "2": "tue", "3": "wed",
    "4": "thu", "5": "fri", "6": "sat",
}


def _normalise_cron_dow(cron_expr: str) -> str:
    """Convert numeric day-of-week values in a 5-field cron to APScheduler names.

    Standard cron uses 0=Sunday; APScheduler 3.x uses 0=Monday.
    Converting to names (sun/mon/…) is unambiguous for both.
    """
    parts = cron_expr.split()
    if len(parts) != 5:
        return cron_expr
    dow = parts[4]
    if dow == "*":
        return cron_expr

    def _replace(m: re.Match[str]) -> str:
        return _DOW_MAP.get(m.group(), m.group())

    normalised = re.sub(r"\b[0-7]\b", _replace, dow)
    parts[4] = normalised
    return " ".join(parts)


def make_cron_expr(repeat: str, time_str: str, days: list[str] | None = None) -> str:
    """Build a cron expression from the schedule form's repeat options.

    Args:
        repeat: 'daily' | 'weekdays' | 'chosen' | 'custom'
        time_str: 'HH:MM' — used for daily/weekdays/chosen
        days: list of lowercase day names (mon, tue, …) — used when repeat='chosen'
    """
    hhmm = time_str.split(":") if ":" in time_str else ["09", "00"]
    h, m = hhmm[0].zfill(2), hhmm[1].zfill(2)
    if repeat == "daily":
        return f"{m} {h} * * *"
    if repeat == "weekdays":
        return f"{m} {h} * * mon-fri"
    if repeat == "chosen" and days:
        return f"{m} {h} * * {','.join(days)}"
    return f"{m} {h} * * *"


def next_runs(cron_expr: str, count: int = 3) -> list[str]:
    """Return the next `count` run times as formatted strings in _TZ timezone."""
    import zoneinfo

    try:
        tz: zoneinfo.ZoneInfo = zoneinfo.ZoneInfo(_TZ)
    except Exception:
        tz = zoneinfo.ZoneInfo("UTC")

    normalised = _normalise_cron_dow(cron_expr)
    try:
        trigger = CronTrigger.from_crontab(normalised, timezone=_TZ)
    except Exception:
        return []

    runs: list[str] = []
    now = datetime.now(tz)
    for _ in range(count):
        nxt = trigger.get_next_fire_time(None, now)
        if nxt is None:
            break
        runs.append(nxt.astimezone(tz).strftime("%a %d %b, %H:%M"))
        now = nxt
    return runs


class SchedulerService:
    def __init__(self) -> None:
        self._scheduler = AsyncIOScheduler()

    def start(self) -> None:
        """Start scheduler and re-register all enabled jobs from DB."""
        jobs = storage.get_all_enabled_scheduler_jobs()
        for job in jobs:
            self._register(job["id"], job["cron_expr"])
        self._scheduler.start()
        _log.info("SchedulerService started — %d job(s) registered", len(jobs))

    def shutdown(self) -> None:
        """Gracefully stop the scheduler."""
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)

    def add_job(self, job_id: int, cron_expr: str) -> None:
        """Register one job with APScheduler. max_instances=1, coalesce=True."""
        self._register(job_id, cron_expr)

    def remove_job(self, job_id: int) -> None:
        """Remove job from APScheduler. No-op if not registered."""
        apscheduler_id = str(job_id)
        if self._scheduler.get_job(apscheduler_id):
            self._scheduler.remove_job(apscheduler_id)

    def pause_job(self, job_id: int) -> None:
        """Pause job in APScheduler."""
        apscheduler_id = str(job_id)
        if self._scheduler.get_job(apscheduler_id):
            self._scheduler.pause_job(apscheduler_id)

    def resume_job(self, job_id: int) -> None:
        """Resume a paused job in APScheduler."""
        apscheduler_id = str(job_id)
        if self._scheduler.get_job(apscheduler_id):
            self._scheduler.resume_job(apscheduler_id)

    async def _fire_job(self, job_id: int) -> None:
        job = storage.get_scheduler_job_by_id(job_id)
        if job is None:
            _log.warning("_fire_job: job_id=%d not found in DB — skipping", job_id)
            return

        user_id: int = job["created_by"]
        if _has_running_job(user_id):
            _log.info(
                "_fire_job: job_id=%d skipped — user_id=%d already has a running job",
                job_id,
                user_id,
            )
            return

        now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        storage.update_scheduler_job_run(job_id, now, "running")
        _log.info("_fire_job: job_id=%d user_id=%d starting", job_id, user_id)

        try:
            await run_pipeline(
                "substack",
                user_id=user_id,
                watchlist_id=int(job["watchlist_id"]),
                keyword_list_id=int(job["keyword_list_id"]),
            )
            status = "completed"
        except Exception:
            status = "failed"
            _log.exception("_fire_job: job_id=%d failed", job_id)

        finished_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        storage.update_scheduler_job_run(job_id, finished_at, status)
        _log.info("_fire_job: job_id=%d user_id=%d → %s", job_id, user_id, status)

    # ── private ────────────────────────────────────────────────────────────────

    def _register(self, job_id: int, cron_expr: str) -> None:
        normalised = _normalise_cron_dow(cron_expr)
        self._scheduler.add_job(
            self._fire_job,
            trigger=CronTrigger.from_crontab(normalised, timezone=_TZ),
            id=str(job_id),
            args=[job_id],
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )


def _has_running_job(user_id: int) -> bool:
    """Return True if any scheduler_job for this user has last_run_status='running'."""
    jobs = storage.get_scheduler_jobs(user_id)
    return any(j.get("last_run_status") == "running" for j in jobs)
