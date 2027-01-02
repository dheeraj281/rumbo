"""
Rumbo JSON API — FastAPI.

All routes require authentication via HttpOnly JWT cookie.
No HTML templates. No CSRF tokens. All responses are JSON.
"""

from __future__ import annotations

import logging
import re
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlparse

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
# Keep noisy third-party loggers at WARNING
logging.getLogger("apscheduler").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("openai").setLevel(logging.WARNING)

_log = logging.getLogger(__name__)

from apscheduler.triggers.cron import CronTrigger
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from delivery.auth import auth_router, get_current_user, limiter
from src.core import storage
from src.core.scheduler import SchedulerService, make_cron_expr, next_runs

_scheduler = SchedulerService()


@asynccontextmanager
async def lifespan(app: FastAPI) -> Any:
    storage.init_db()
    reset = storage.reset_stuck_scheduler_jobs()
    if reset:
        _log.info("lifespan: reset %d stuck running job(s) to failed", reset)
    _scheduler.start()
    yield
    _scheduler.shutdown()


app = FastAPI(title="Rumbo API", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # type: ignore[arg-type]
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)


# ── Helpers ────────────────────────────────────────────────────────────────────

def _enrich_drafts(drafts: list[dict[str, Any]], user_id: int) -> list[dict[str, Any]]:
    for d in drafts:
        d["source_post_title"] = None
        d["source_post_author"] = None
        if d.get("type") == "comment" and d.get("source_post_url"):
            post = storage.get_post_by_url(d["source_post_url"], user_id=user_id)
            if post:
                d["source_post_title"] = post.get("title")
                d["source_post_author"] = post.get("author_name")
    return drafts


def _word_count(text: str) -> int:
    return len(text.split()) if text else 0


def _parse_substack_handle(raw: str) -> tuple[str, str]:
    raw = raw.strip()
    if raw.startswith("https://") or raw.startswith("http://"):
        parsed = urlparse(raw)
        host = parsed.hostname or ""
        if host in ("substack.com", "www.substack.com"):
            path = parsed.path.strip("/")
            if path.startswith("@"):
                return path[1:], "user"
            return re.sub(r"[^a-z0-9_-]", "", path.lower()), "unknown"
        subdomain = host.split(".")[0] if host.count(".") >= 1 else host
        return re.sub(r"[^a-z0-9_-]", "", subdomain.lower()), "publication"
    return re.sub(r"[^a-z0-9_-]", "", raw.lstrip("@").lower()), "unknown"


# ── Request body models ────────────────────────────────────────────────────────

class DraftEditBody(BaseModel):
    content: str


class PolishBody(BaseModel):
    draft_type: str = "note"
    keyword: str
    rough_draft: str


class PolishSaveBody(BaseModel):
    content: str
    keyword: str = ""


class ScheduleBody(BaseModel):
    name: str
    repeat: str = "daily"
    run_time: str = "09:00"
    cron_expr: str = ""
    watchlist_id: int
    keyword_list_id: int
    days: list[str] = []


class WatchlistCreateBody(BaseModel):
    name: str
    handle: str
    entry_type: str = "user"
    display_name: str = ""


class WatchlistEntryBody(BaseModel):
    handle: str
    entry_type: str = "user"
    display_name: str = ""


class KeywordListCreateBody(BaseModel):
    name: str
    keywords: list[str]


class KeywordsAddBody(BaseModel):
    keywords: list[str]


# ── Review queue ───────────────────────────────────────────────────────────────

@app.get("/api/drafts")
async def get_drafts(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    pending = _enrich_drafts(storage.get_pending_drafts(user_id=user_id), user_id)
    approved = _enrich_drafts(storage.get_approved_drafts(user_id=user_id), user_id)
    counts = storage.get_draft_counts(user_id=user_id)
    runs = storage.get_recent_pipeline_runs(user_id=user_id, limit=1)

    for d in pending + approved:
        d["word_count"] = _word_count(d.get("content", ""))

    return {
        "pending": pending,
        "approved": approved,
        "counts": counts,
        "last_run": runs[0] if runs else None,
    }


@app.post("/api/drafts/{draft_id}/approve")
async def approve_draft(
    draft_id: int,
    body: DraftEditBody,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    if storage.update_draft_content(draft_id, body.content, user_id=user_id) == 0:
        raise HTTPException(status_code=404, detail="Draft not found")
    storage.update_draft_status(draft_id, "approved", user_id=user_id)
    return {"ok": True}


@app.post("/api/drafts/{draft_id}/reject")
async def reject_draft(
    draft_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    if storage.update_draft_status(draft_id, "rejected", user_id=user_id) == 0:
        raise HTTPException(status_code=404, detail="Draft not found")
    return {"ok": True}


@app.patch("/api/drafts/{draft_id}")
async def edit_draft(
    draft_id: int,
    body: DraftEditBody,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    if storage.update_draft_content(draft_id, body.content, user_id=user_id) == 0:
        raise HTTPException(status_code=404, detail="Draft not found")
    return {"ok": True}


# ── Polish a draft ─────────────────────────────────────────────────────────────

@app.post("/api/polish")
@limiter.limit("10/hour")
async def polish(
    request: Request,
    body: PolishBody,
    _cu: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    from src.core.voice_profile import load_voice_profile
    from src.core.llm import default_llm_client
    from src.substack.generator import SubstackGenerator

    try:
        voice = load_voice_profile()
        llm = default_llm_client()
        gen = SubstackGenerator(voice, llm)
        draft = await gen.generate_from_draft(body.rough_draft, [body.keyword])
        return {"result": draft.content, "error": None}
    except Exception as exc:
        _log.exception("Polish failed: %s", exc)
        return {"result": None, "error": "Polishing failed — check the server log for details."}


@app.post("/api/polish/save", status_code=201)
async def polish_save(
    body: PolishSaveBody,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    from src.core.schemas import BaseDraft
    user_id: int = int(current_user["id"])
    draft = BaseDraft(
        platform="substack",
        type="note",
        content=body.content,
        source="user_draft",
        angle_used=body.keyword or None,
        status="needs_review",
    )
    draft_id = storage.save_draft(draft, user_id=user_id)
    return {"draft_id": draft_id}


# ── Run history ────────────────────────────────────────────────────────────────

@app.get("/api/runs")
async def run_history(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    import json
    user_id: int = int(current_user["id"])
    runs = storage.get_recent_pipeline_runs(user_id=user_id, limit=20)
    for r in runs:
        r["errors_list"] = json.loads(r.get("errors", "[]"))
        r["sources_failed_list"] = json.loads(r.get("sources_failed", "[]"))
    return {"runs": runs}


# ── Schedules ──────────────────────────────────────────────────────────────────

@app.get("/api/schedules")
async def schedules_list(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    jobs = storage.get_scheduler_jobs(user_id)
    watchlists = storage.get_user_watchlists(user_id)
    keyword_lists = storage.get_user_keyword_lists(user_id)
    return {
        "jobs": jobs,
        "watchlists": watchlists,
        "keyword_lists": keyword_lists,
        "first_visit": not watchlists or not keyword_lists,
    }


@app.post("/api/schedules", status_code=201)
async def schedules_create(
    body: ScheduleBody,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    errors: dict[str, str] = {}

    if not body.name.strip():
        errors["name"] = "Name is required."
    if not storage.get_watchlist_detail(body.watchlist_id, user_id):
        errors["watchlist_id"] = "Watchlist not found."
    if not storage.get_keyword_list_detail(body.keyword_list_id, user_id):
        errors["keyword_list_id"] = "Keyword list not found."

    if body.repeat == "custom":
        final_cron = body.cron_expr.strip()
        try:
            CronTrigger.from_crontab(final_cron)
        except Exception:
            errors["cron_expr"] = f"Invalid cron expression: {final_cron!r}"
    elif body.repeat == "chosen":
        if not body.days:
            errors["days"] = "Select at least one day."
        final_cron = make_cron_expr("chosen", body.run_time, body.days)
    else:
        final_cron = make_cron_expr(body.repeat, body.run_time)

    if errors:
        raise HTTPException(status_code=422, detail=errors)

    job_id = storage.create_scheduler_job(
        name=body.name.strip(),
        cron_expr=final_cron,
        watchlist_id=body.watchlist_id,
        keyword_list_id=body.keyword_list_id,
        created_by=user_id,
    )
    _scheduler.add_job(job_id, final_cron)
    job = storage.get_scheduler_job(job_id, user_id)
    return {"job": job}


@app.get("/api/schedules/{job_id}")
async def schedule_get(
    job_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    job = storage.get_scheduler_job(job_id, user_id)
    if not job:
        raise HTTPException(status_code=404, detail="Schedule not found")
    runs = next_runs(job["cron_expr"])
    return {"job": job, "next_runs": runs}


@app.put("/api/schedules/{job_id}")
async def schedule_update(
    job_id: int,
    body: ScheduleBody,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    job = storage.get_scheduler_job(job_id, user_id)
    if not job:
        raise HTTPException(status_code=404, detail="Schedule not found")

    errors: dict[str, str] = {}
    if not body.name.strip():
        errors["name"] = "Name is required."
    if not storage.get_watchlist_detail(body.watchlist_id, user_id):
        errors["watchlist_id"] = "Watchlist not found."
    if not storage.get_keyword_list_detail(body.keyword_list_id, user_id):
        errors["keyword_list_id"] = "Keyword list not found."

    if body.repeat == "custom":
        final_cron = body.cron_expr.strip()
        try:
            CronTrigger.from_crontab(final_cron)
        except Exception:
            errors["cron_expr"] = f"Invalid cron expression: {final_cron!r}"
    elif body.repeat == "chosen":
        if not body.days:
            errors["days"] = "Select at least one day."
        final_cron = make_cron_expr("chosen", body.run_time, body.days)
    else:
        final_cron = make_cron_expr(body.repeat, body.run_time)

    if errors:
        raise HTTPException(status_code=422, detail=errors)

    storage.update_scheduler_job(
        job_id=job_id,
        user_id=user_id,
        name=body.name.strip(),
        cron_expr=final_cron,
        watchlist_id=body.watchlist_id,
        keyword_list_id=body.keyword_list_id,
    )
    if job["enabled"]:
        _scheduler.add_job(job_id, final_cron)
    updated = storage.get_scheduler_job(job_id, user_id)
    return {"job": updated}


@app.delete("/api/schedules/{job_id}")
async def schedules_delete(
    job_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    storage.delete_scheduler_job(job_id, user_id)
    _scheduler.remove_job(job_id)
    return {"ok": True}


@app.post("/api/schedules/{job_id}/enable")
async def schedules_enable(
    job_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    job = storage.get_scheduler_job(job_id, user_id)
    if not job:
        raise HTTPException(status_code=404, detail="Schedule not found")
    storage.enable_scheduler_job(job_id, user_id)
    _scheduler.add_job(job_id, job["cron_expr"])
    return {"ok": True}


@app.post("/api/schedules/{job_id}/disable")
async def schedules_disable(
    job_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    storage.disable_scheduler_job(job_id, user_id)
    _scheduler.remove_job(job_id)
    return {"ok": True}


# ── Watchlists ─────────────────────────────────────────────────────────────────

@app.get("/api/watchlists")
async def watchlists_list(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    return {"watchlists": storage.get_watchlists_for_user(user_id)}


@app.post("/api/watchlists", status_code=201)
async def watchlist_create(
    body: WatchlistCreateBody,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    errors: dict[str, str] = {}

    name = body.name.strip()
    if not name:
        errors["name"] = "Name is required."

    identifier = ""
    resolved_type = body.entry_type
    if body.handle.strip():
        identifier, inferred = _parse_substack_handle(body.handle)
        if not identifier:
            errors["handle"] = "Could not parse this handle or URL."
        elif inferred != "unknown":
            resolved_type = inferred
    else:
        errors["handle"] = "Add at least one account."

    if errors:
        raise HTTPException(status_code=422, detail=errors)

    wl_id = storage.create_watchlist(user_id, name)
    try:
        storage.add_watchlist_entry(wl_id, resolved_type, identifier, body.display_name.strip())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"handle": str(exc)})

    watchlist = storage.get_watchlist_detail(wl_id, user_id)
    return {"watchlist": watchlist}


@app.get("/api/watchlists/{watchlist_id}")
async def watchlist_detail(
    watchlist_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    wl = storage.get_watchlist_detail(watchlist_id, user_id)
    if not wl:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    return {"watchlist": wl}


@app.delete("/api/watchlists/{watchlist_id}")
async def watchlist_delete(
    watchlist_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    try:
        storage.delete_watchlist(watchlist_id, user_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"ok": True}


@app.post("/api/watchlists/{watchlist_id}/entries", status_code=201)
async def watchlist_add_entry(
    watchlist_id: int,
    body: WatchlistEntryBody,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    wl = storage.get_watchlist_detail(watchlist_id, user_id)
    if not wl:
        raise HTTPException(status_code=404, detail="Watchlist not found")

    identifier, inferred = _parse_substack_handle(body.handle)
    resolved_type = inferred if inferred != "unknown" else body.entry_type

    if not identifier:
        raise HTTPException(status_code=422, detail={"handle": "Could not parse this handle or URL."})

    try:
        storage.add_watchlist_entry(watchlist_id, resolved_type, identifier, body.display_name.strip())
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    updated = storage.get_watchlist_detail(watchlist_id, user_id)
    return {"watchlist": updated}


@app.delete("/api/watchlists/{watchlist_id}/entries/{entry_id}")
async def watchlist_remove_entry(
    watchlist_id: int,
    entry_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    storage.remove_watchlist_entry(entry_id, watchlist_id, user_id)
    return {"ok": True}


# ── Keyword lists ──────────────────────────────────────────────────────────────

@app.get("/api/keyword-lists")
async def keyword_lists_list(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    return {"keyword_lists": storage.get_keyword_lists_for_user(user_id)}


@app.post("/api/keyword-lists", status_code=201)
async def keyword_list_create(
    body: KeywordListCreateBody,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    errors: dict[str, str] = {}

    name = body.name.strip()
    if not name:
        errors["name"] = "Name is required."
    if not body.keywords:
        errors["keywords"] = "Add at least one keyword."

    if errors:
        raise HTTPException(status_code=422, detail=errors)

    kl_id = storage.create_keyword_list(user_id, name)
    storage.add_keyword_entries(kl_id, body.keywords)
    kl = storage.get_keyword_list_detail(kl_id, user_id)
    return {"keyword_list": kl}


@app.get("/api/keyword-lists/{keyword_list_id}")
async def keyword_list_detail(
    keyword_list_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    kl = storage.get_keyword_list_detail(keyword_list_id, user_id)
    if not kl:
        raise HTTPException(status_code=404, detail="Keyword list not found")
    return {"keyword_list": kl}


@app.delete("/api/keyword-lists/{keyword_list_id}")
async def keyword_list_delete(
    keyword_list_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    try:
        storage.delete_keyword_list(keyword_list_id, user_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return {"ok": True}


@app.post("/api/keyword-lists/{keyword_list_id}/keywords", status_code=201)
async def keyword_list_add(
    keyword_list_id: int,
    body: KeywordsAddBody,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    kl = storage.get_keyword_list_detail(keyword_list_id, user_id)
    if not kl:
        raise HTTPException(status_code=404, detail="Keyword list not found")
    if not body.keywords:
        raise HTTPException(status_code=422, detail={"keywords": "Enter at least one keyword."})
    storage.add_keyword_entries(keyword_list_id, body.keywords)
    updated = storage.get_keyword_list_detail(keyword_list_id, user_id)
    return {"keyword_list": updated}


@app.delete("/api/keyword-lists/{keyword_list_id}/keywords/{entry_id}")
async def keyword_list_remove(
    keyword_list_id: int,
    entry_id: int,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id: int = int(current_user["id"])
    storage.remove_keyword_entry(entry_id, keyword_list_id, user_id)
    return {"ok": True}
