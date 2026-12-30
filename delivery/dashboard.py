"""
Draft review dashboard — FastAPI + Jinja2.

No business logic here — route handlers call storage functions only.
Design: docs/features/07-dashboard/DESIGN.md
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from src.core import storage

_BASE = Path(__file__).parent

app = FastAPI(title="Rumbo")
app.mount("/static", StaticFiles(directory=_BASE / "static"), name="static")
templates = Jinja2Templates(directory=_BASE / "templates")


# ── Helpers ────────────────────────────────────────────────────────────────────

def _enrich_drafts(drafts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Attach source_post_title / source_post_author from discovered_posts for comment drafts."""
    for d in drafts:
        d["source_post_title"] = None
        d["source_post_author"] = None
        if d.get("type") == "comment" and d.get("source_post_url"):
            post = storage.get_post_by_url(d["source_post_url"])
            if post:
                d["source_post_title"] = post.get("title")
                d["source_post_author"] = post.get("author_name")
    return drafts


def _word_count(text: str) -> int:
    return len(text.split()) if text else 0


# ── Review queue ───────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def queue(
    request: Request,
    tab: str = "notes",
    status: str = "any",
    sort: str = "newest",
    q: str = "",
) -> HTMLResponse:
    pending = _enrich_drafts(storage.get_pending_drafts())
    approved = _enrich_drafts(storage.get_approved_drafts())
    counts = storage.get_draft_counts()
    runs = storage.get_recent_pipeline_runs(limit=1)
    last_run = runs[0] if runs else None

    for d in pending + approved:
        d["word_count"] = _word_count(d.get("content", ""))

    return templates.TemplateResponse(request, "queue.html", {
        "pending": pending,
        "approved": approved,
        "counts": counts,
        "last_run": last_run,
        "active_tab": tab,
        "filter_status": status,
        "filter_sort": sort,
        "filter_q": q,
        "page": "queue",
    })


# ── Draft actions ──────────────────────────────────────────────────────────────

@app.post("/drafts/{draft_id}/approve")
async def approve_draft(
    draft_id: int,
    content: str = Form(...),
) -> RedirectResponse:
    storage.update_draft_content(draft_id, content)
    storage.update_draft_status(draft_id, "approved")
    return RedirectResponse("/", status_code=303)


@app.post("/drafts/{draft_id}/reject")
async def reject_draft(draft_id: int) -> RedirectResponse:
    storage.update_draft_status(draft_id, "rejected")
    return RedirectResponse("/", status_code=303)


@app.post("/drafts/{draft_id}/edit")
async def edit_draft(
    draft_id: int,
    content: str = Form(...),
) -> RedirectResponse:
    storage.update_draft_content(draft_id, content)
    return RedirectResponse("/", status_code=303)


# ── Polish a draft ─────────────────────────────────────────────────────────────

@app.get("/polish", response_class=HTMLResponse)
async def polish_get(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "polish.html", {
        "page": "polish",
        "result": None,
        "error": None,
        "draft_type": "note",
        "keyword": "",
        "rough_draft": "",
    })


@app.post("/polish", response_class=HTMLResponse)
async def polish_post(
    request: Request,
    draft_type: str = Form("note"),
    keyword: str = Form(...),
    rough_draft: str = Form(...),
) -> HTMLResponse:
    from src.core.voice_profile import load_voice_profile
    from src.core.llm import default_llm_client
    from src.substack.generator import SubstackGenerator

    error: str | None = None
    result: str | None = None

    try:
        voice = load_voice_profile()
        llm = default_llm_client()
        gen = SubstackGenerator(voice, llm)
        draft = await gen.generate_from_draft(rough_draft, [keyword])
        result = draft.content
    except Exception as exc:
        error = str(exc)

    return templates.TemplateResponse(request, "polish.html", {
        "page": "polish",
        "result": result,
        "error": error,
        "draft_type": draft_type,
        "keyword": keyword,
        "rough_draft": rough_draft,
    })


@app.post("/polish/save")
async def polish_save(
    content: str = Form(...),
    keyword: str = Form(""),
) -> RedirectResponse:
    from src.core.schemas import BaseDraft
    draft = BaseDraft(
        platform="substack",
        type="note",
        content=content,
        source="user_draft",
        angle_used=keyword or None,
        status="needs_review",
    )
    storage.save_draft(draft)
    return RedirectResponse("/", status_code=303)


# ── Run history ────────────────────────────────────────────────────────────────

@app.get("/runs", response_class=HTMLResponse)
async def run_history(request: Request) -> HTMLResponse:
    import json
    runs = storage.get_recent_pipeline_runs(limit=20)
    for r in runs:
        r["errors_list"] = json.loads(r.get("errors", "[]"))
        r["sources_failed_list"] = json.loads(r.get("sources_failed", "[]"))
    return templates.TemplateResponse(request, "runs.html", {
        "runs": runs,
        "page": "runs",
    })
