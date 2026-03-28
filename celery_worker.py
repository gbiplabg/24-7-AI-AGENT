"""
Celery worker entry point.
Run with:
    celery -A celery_worker.celery_app worker --loglevel=info
    celery -A celery_worker.celery_app beat   --loglevel=info  (scheduler)
"""
from app.workers.celery_app import celery_app  # noqa: F401

# Importing tasks ensures they're registered on worker start
import app.workers.tasks  # noqa: F401
