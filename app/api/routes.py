"""
FastAPI route definitions.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

from app.config import settings
from app.storage import file_store

router = APIRouter()


# ── Health ────────────────────────────────────────────────────────────────────

@router.get("/health", tags=["system"])
def health() -> dict:
    return {
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "1.0.0",
    }


# ── Emails ────────────────────────────────────────────────────────────────────

@router.get("/emails", tags=["emails"])
def get_emails(limit: int = 50, skip: int = 0) -> dict:
    records = file_store.read_all(settings.emails_file)
    total = len(records)
    page = records[skip: skip + limit]
    return {"total": total, "limit": limit, "skip": skip, "items": page}


# ── Finance ───────────────────────────────────────────────────────────────────

@router.get("/finance", tags=["finance"])
def get_finance(
    category: str | None = None,
    urgency: str | None = None,
    limit: int = 50,
    skip: int = 0,
) -> dict:
    records = file_store.read_all(settings.finance_file)

    if category:
        records = [r for r in records if r.get("category") == category]
    if urgency:
        records = [r for r in records if r.get("urgency") == urgency]

    total = len(records)
    page = records[skip: skip + limit]
    return {"total": total, "limit": limit, "skip": skip, "items": page}


# ── Reports ───────────────────────────────────────────────────────────────────

@router.get("/reports", tags=["reports"])
def list_reports() -> dict:
    return {"reports": file_store.list_reports()}


@router.get("/reports/daily", tags=["reports"], response_class=PlainTextResponse)
def get_daily_report() -> str:
    from app.utils.logger import app_logger
    filename = f"daily_{datetime.now(timezone.utc).strftime('%Y%m%d')}.md"
    content = file_store.read_report(filename)
    if content is None:
        # Generate on-demand if not yet created today
        try:
            from app.agents.report_agent import report_agent
            content = report_agent.daily_report()
        except Exception as exc:
            app_logger.error("On-demand daily report failed: %s", exc)
            raise HTTPException(status_code=503, detail="Report generation failed — check LLM config")
    return content


@router.get("/reports/weekly", tags=["reports"], response_class=PlainTextResponse)
def get_weekly_report() -> str:
    from app.utils.logger import app_logger
    filename = f"weekly_{datetime.now(timezone.utc).strftime('%Y%m%d')}.md"
    content = file_store.read_report(filename)
    if content is None:
        try:
            from app.agents.report_agent import report_agent
            content = report_agent.weekly_report()
        except Exception as exc:
            app_logger.error("On-demand weekly report failed: %s", exc)
            raise HTTPException(status_code=503, detail="Report generation failed — check LLM config")
    return content


# ── Manual trigger ────────────────────────────────────────────────────────────

@router.post("/trigger/manual-scan", tags=["admin"])
def manual_scan() -> dict:
    try:
        from app.workers.tasks import run_email_scan
        result = run_email_scan.delay()
        return {"status": "queued", "task_id": result.id}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Could not queue task: {exc}")


@router.post("/trigger/daily-report", tags=["admin"])
def trigger_daily_report() -> dict:
    from app.workers.tasks import generate_daily_report
    result = generate_daily_report.delay()
    return {"status": "queued", "task_id": result.id}
