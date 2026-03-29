import os

from celery import Celery
from celery.schedules import crontab

broker = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/1")
backend = os.environ.get("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")

celery_app = Celery("apex", broker=broker, backend=backend)
celery_app.conf.task_default_queue = "apex"
celery_app.conf.imports = ("app.worker.tasks",)
# TZ §3.1: daily refresh for saved companies (UTC).
celery_app.conf.beat_schedule = {
    "intelligence-daily-refresh": {
        "task": "apex.intelligence.refresh_all",
        "schedule": crontab(hour=3, minute=0),
    },
}
