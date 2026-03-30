# """
# Celery application factory and Beat schedule.
# """
# from __future__ import annotations

# from celery import Celery
# from celery.schedules import crontab

# from app.config import settings

# celery_app = Celery(
#     "finmail",
#     broker=settings.redis_url,
#     backend=settings.redis_url,
#     include=["app.workers.tasks"],
# )

# celery_app.conf.update(
#     # Serialisation
#     task_serializer="json",
#     result_serializer="json",
#     accept_content=["json"],
#     # Timezone
#     timezone="UTC",
#     enable_utc=True,
#     # Reliability
#     task_acks_late=True,
#     task_reject_on_worker_lost=True,
#     worker_prefetch_multiplier=1,
#     # Result TTL
#     result_expires=3600,
#     # Beat schedule
#     beat_schedule={
#         "email-scan-every-90s": {
#             "task": "tasks.run_email_scan",
#             "schedule": settings.poll_interval_seconds,
#         },
#         "daily-report-midnight": {
#             "task": "tasks.generate_daily_report",
#             "schedule": crontab(hour=0, minute=5),
#         },
#         "weekly-report-sunday": {
#             "task": "tasks.generate_weekly_report",
#             "schedule": crontab(hour=1, minute=0, day_of_week=0),
#         },
#     },
# )


"""
Celery application factory and Beat schedule.
"""
from __future__ import annotations

import sys

from celery import Celery
from celery.schedules import crontab

from app.config import settings

# Windows requires 'solo' pool — multiprocessing shared memory is restricted
_POOL = "solo" if sys.platform == "win32" else "prefork"

# celery_app = Celery(
#     "finmail",
#     broker=settings.redis_url,
#     backend=settings.redis_url,
#     include=["app.workers.tasks"],
# )

# celery_app.conf.update(
#     # Windows-safe pool
#     worker_pool=_POOL,
#     # Serialisation
#     task_serializer="json",
#     result_serializer="json",
#     accept_content=["json"],
#     # Timezone
#     timezone="UTC",
#     enable_utc=True,
#     # Reliability
#     task_acks_late=True,
#     task_reject_on_worker_lost=True,
#     worker_prefetch_multiplier=1,
#     # Result TTL
#     result_expires=3600,
#     # Beat schedule
#     beat_schedule={
#         "email-scan-every-90s": {
#             "task": "tasks.run_email_scan",
#             "schedule": settings.poll_interval_seconds,
#         },
#         "daily-report-midnight": {
#             "task": "tasks.generate_daily_report",
#             "schedule": crontab(hour=0, minute=5),
#         },
#         "weekly-report-sunday": {
#             "task": "tasks.generate_weekly_report",
#             "schedule": crontab(hour=1, minute=0, day_of_week=0),
#         },
#     },
# )


celery_app = Celery(
    "filecheck",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    worker_pool=_POOL,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    result_expires=3600,
    beat_schedule={
        "email-scan-every-70s": {
            "task": "tasks.run_email_scan",
            "schedule": settings.poll_interval_seconds,
        },
    },
)

