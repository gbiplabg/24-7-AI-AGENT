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

from app.config import settings


# ── Individual email processing ───────────────────────────────────────────────

# @celery_app.task(
#     bind=True,
#     name="tasks.process_email",
#     max_retries=3,
#     default_retry_delay=10,
#     acks_late=True,
# )
# def process_email(self, email_record: dict) -> dict:
#     """
#     1. Run finance agent on one email.
#     2. Save to file store.
#     3. Send notification if finance-related.
#     Returns the merged record.
#     """
#     try:
#         from app.agents.finance_agent import finance_agent
#         from app.config import settings
#         from app.storage import file_store
#         from app.services.notification_service import send_finance_alert

#         # Duplicate check
#         if file_store.record_exists(settings.emails_file, "message_id", email_record.get("message_id")):
#             app_logger.info("Skipping duplicate email: %s", email_record.get("subject"))
#             return {"skipped": True, "reason": "duplicate"}

#         # Persist raw email
#         file_store.append_record(settings.emails_file, email_record)

#         # AI analysis
#         extraction = finance_agent.analyse_safe(email_record)
#         ext_dict = extraction.model_dump()

#         if extraction.is_finance_related:
#             finance_record = {**email_record, **ext_dict}
#             file_store.append_record(settings.finance_file, finance_record)
#             send_finance_alert(email_record, ext_dict)
#             app_logger.info(
#                 "Finance email saved: '%s' | category=%s amount=%s",
#                 email_record.get("subject"), ext_dict.get("category"), ext_dict.get("amount"),
#             )
#         else:
#             app_logger.debug("Non-finance email skipped: '%s'", email_record.get("subject"))

#         return {"processed": True, "is_finance": extraction.is_finance_related, **ext_dict}

#     except Exception as exc:
#         app_logger.error("process_email task failed: %s — retrying", exc)
#         raise self.retry(exc=exc)


# # ── Email scan (periodic) ─────────────────────────────────────────────────────

# @celery_app.task(name="tasks.run_email_scan")
# def run_email_scan() -> dict:
#     """Fetch unread emails and dispatch individual processing tasks."""
#     from app.services.email_service import email_service

#     emails = email_service.fetch_unread(limit=30)
#     dispatched = 0
#     for em in emails:
#         process_email.delay(em)
#         dispatched += 1

#     app_logger.info("Email scan complete — dispatched %d tasks", dispatched)
#     return {"dispatched": dispatched}


# # ── Reports ───────────────────────────────────────────────────────────────────

# @celery_app.task(name="tasks.generate_daily_report")
# def generate_daily_report() -> str:
#     from app.agents.report_agent import report_agent
#     content = report_agent.daily_report()
#     return content[:500]   # return preview to Celery result backend


# @celery_app.task(name="tasks.generate_weekly_report")
# def generate_weekly_report() -> str:
#     from app.agents.report_agent import report_agent
#     content = report_agent.weekly_report()
#     return content[:500]






# %#########################################









# @celery_app.task(name="tasks.run_email_scan")
# def run_email_scan() -> dict:
#     """
#     Fetch the latest 10 emails and dispatch a process_email task for each.
#     Uses limit=10 (not 30 like before).
#     """
#     from app.services.email_service import email_service

#     emails = email_service.fetch_unread(limit=10)   # ← latest 10 only
#     dispatched = 0

#     for em in emails:
#         process_email.delay(em)
#         dispatched += 1

#     app_logger.info("Email scan complete — dispatched %d tasks", dispatched)
#     return {"dispatched": dispatched}


# # ── Task 2: Per-email file check ──────────────────────────────────────────────

# @celery_app.task(
#     bind=True,
#     name="tasks.process_email",
#     max_retries=3,
#     default_retry_delay=10,
#     acks_late=True,
# )
# def process_email(self, email_record: dict) -> dict:
#     """
#     For one email:
#       1. Extract file names from body via LLM
#       2. Match against expected_files.txt registry
#       3. Send ✅ notification if all found, ❌ alert if any missing
#     """
#     try:
#         from app.agents.file_check_agent import file_check_agent
#         from app.storage import file_store
#         from app.services.notification_service import send_file_found, send_file_missing

#         # ── Duplicate guard ──────────────────────────────────────────────────
#         if file_store.record_exists(
#             settings.emails_file, "message_id", email_record.get("message_id")
#         ):
#             app_logger.info("Skipping duplicate: %s", email_record.get("subject"))
#             return {"skipped": True, "reason": "duplicate"}

#         # ── Persist raw email ────────────────────────────────────────────────
#         file_store.append_record(settings.emails_file, email_record)

#         # ── Run file-check agent ─────────────────────────────────────────────
#         result = file_check_agent.check_safe(email_record)

#         if result.error:
#             app_logger.error(
#                 "FileCheckAgent error on '%s': %s",
#                 email_record.get("subject"), result.error
#             )
#             return {"error": result.error}

#         # ── No files mentioned at all — nothing to do ────────────────────────
#         if not result.all_mentioned:
#             app_logger.info(
#                 "No file names detected in '%s' — skipping notifications",
#                 email_record.get("subject"),
#             )
#             return {"no_files_mentioned": True}

#         # ── Route by outcome ─────────────────────────────────────────────────
#         if result.missing:
#             # One or more files are absent from the registry
#             send_file_missing(
#                 email=email_record,
#                 missing=result.missing,
#                 found=result.found,
#             )
#             app_logger.warning(
#                 "MISSING files in '%s': %s",
#                 email_record.get("subject"), result.missing,
#             )
#         else:
#             # Every mentioned file is confirmed present
#             send_file_found(email=email_record, found=result.found)
#             app_logger.info(
#                 "All files FOUND for '%s': %s",
#                 email_record.get("subject"), result.found,
#             )

#         return {
#             "processed":     True,
#             "all_mentioned": result.all_mentioned,
#             "found":         result.found,
#             "missing":       result.missing,
#         }

#     except Exception as exc:
#         app_logger.error("process_email task failed: %s — retrying", exc)
#         raise self.retry(exc=exc)


###############%%%%%%%%%%%%%%%%%%%%%%%%%

@celery_app.task(name="tasks.run_email_scan")
def run_email_scan() -> dict:
    """
    Fetch the latest 10 unread emails and dispatch a process_email task for each.
    """
    from app.services.email_service import email_service

    emails = email_service.fetch_new(limit=10)  # ← fix: fetch_new not fetch_unread
    dispatched = 0

    for em in emails:
        process_email.delay(em)
        dispatched += 1

    app_logger.info("Email scan complete — dispatched %d tasks", dispatched)
    return {"dispatched": dispatched}



@celery_app.task(
    bind=True,
    name="tasks.process_email",
    max_retries=3,
    default_retry_delay=10,
    acks_late=True,
)
def process_email(self, email_record: dict) -> dict:
    try:
        from app.agents.file_check_agent import file_check_agent
        from app.storage import file_store
        from app.services.notification_service import send_file_found, send_file_missing
        from app.services.email_service import email_service   # ✅ ADD THIS

        # ── Duplicate guard ──────────────────────────────────
        if file_store.record_exists(
            settings.emails_file, "message_id", email_record.get("message_id")
        ):
            app_logger.info("Skipping duplicate: %s", email_record.get("subject"))

            # ✅ still mark as read (important!)
            email_service.mark_as_read(email_record["uid"])

            return {"skipped": True, "reason": "duplicate"}

        # ── Persist raw email ────────────────────────────────
        file_store.append_record(settings.emails_file, email_record)

        # ── Run agent ────────────────────────────────────────
        result = file_check_agent.check_safe(email_record)

        if result.error:
            raise Exception(result.error)

        if not result.all_mentioned:
            app_logger.info("No file names in '%s'", email_record.get("subject"))

            # ✅ mark as read
            email_service.mark_as_read(email_record["uid"])

            return {"no_files_mentioned": True}

        # ── Notify ───────────────────────────────────────────
        if result.missing:
            send_file_missing(
                email=email_record,
                missing=result.missing,
                found=result.found,
            )
        else:
            send_file_found(email=email_record, found=result.found)

        # ✅ CRITICAL: mark as read AFTER success
        email_service.mark_as_read(email_record["uid"])

        return {
            "processed": True,
            "all_mentioned": result.all_mentioned,
            "found": result.found,
            "missing": result.missing,
        }

    except Exception as exc:
        app_logger.error("process_email failed: %s", exc)
        raise self.retry(exc=exc)