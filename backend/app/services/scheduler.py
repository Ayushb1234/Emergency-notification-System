from __future__ import annotations
import os
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from datetime import datetime
from sqlalchemy.orm import Session
from ..db import SessionLocal
from .notifier import deliver_alerts

def _job():
    db: Session = SessionLocal()
    try:
        count = deliver_alerts(db)
        # print(f"[scheduler] delivered {count} notifications @ {datetime.utcnow().isoformat()}Z")
    finally:
        db.close()

def start_scheduler():
    interval_s = int(os.getenv("SCHEDULER_INTERVAL_SECONDS", "60"))
    scheduler = BackgroundScheduler(daemon=True)
    scheduler.add_job(_job, IntervalTrigger(seconds=interval_s), id="reminder_job", replace_existing=True)
    scheduler.start()
    return scheduler
