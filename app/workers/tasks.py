"""
Celery task definitions.

Tasks
─────
process_email       – classify + extract a single email
run_email_scan      – fetch unread emails and queue individual tasks
generate_daily_report   – triggered by Celery Beat
generate_weekly_report  – triggered by Celery Beat (optional manual)
"""
from __future__ import annotations

from app.workers.celery_app import celery_app
from app.utils.logger import app_logger


# ── Individual email processing ───────────────────────────────────────────────

@celery_app.task(
    bind=True,
    name="tasks.process_email",
    max_retries=3,
    default_retry_delay=10,
    acks_late=True,
)
def process_email(self, email_record: dict) -> dict:
    """
    1. Run finance agent on one email.
    2. Save to file store.
    3. Send notification if finance-related.
    Returns the merged record.
    """
    try:
        from app.agents.finance_agent import finance_agent
        from app.config import settings
        from app.storage import file_store
        from app.services.notification_service import send_finance_alert

        # Duplicate check
        if file_store.record_exists(settings.emails_file, "message_id", email_record.get("message_id")):
            app_logger.info("Skipping duplicate email: %s", email_record.get("subject"))
            return {"skipped": True, "reason": "duplicate"}

        # Persist raw email
        file_store.append_record(settings.emails_file, email_record)

        # AI analysis
        extraction = finance_agent.analyse_safe(email_record)
        ext_dict = extraction.model_dump()

        if extraction.is_finance_related:
            finance_record = {**email_record, **ext_dict}
            file_store.append_record(settings.finance_file, finance_record)
            send_finance_alert(email_record, ext_dict)
            app_logger.info(
                "Finance email saved: '%s' | category=%s amount=%s",
                email_record.get("subject"), ext_dict.get("category"), ext_dict.get("amount"),
            )
        else:
            app_logger.debug("Non-finance email skipped: '%s'", email_record.get("subject"))

        return {"processed": True, "is_finance": extraction.is_finance_related, **ext_dict}

    except Exception as exc:
        app_logger.error("process_email task failed: %s — retrying", exc)
        raise self.retry(exc=exc)


# ── Email scan (periodic) ─────────────────────────────────────────────────────

@celery_app.task(name="tasks.run_email_scan")
def run_email_scan() -> dict:
    """Fetch unread emails and dispatch individual processing tasks."""
    from app.services.email_service import email_service

    emails = email_service.fetch_unread(limit=30)
    dispatched = 0
    for em in emails:
        process_email.delay(em)
        dispatched += 1

    app_logger.info("Email scan complete — dispatched %d tasks", dispatched)
    return {"dispatched": dispatched}


# ── Reports ───────────────────────────────────────────────────────────────────

@celery_app.task(name="tasks.generate_daily_report")
def generate_daily_report() -> str:
    from app.agents.report_agent import report_agent
    content = report_agent.daily_report()
    return content[:500]   # return preview to Celery result backend


@celery_app.task(name="tasks.generate_weekly_report")
def generate_weekly_report() -> str:
    from app.agents.report_agent import report_agent
    content = report_agent.weekly_report()
    return content[:500]
