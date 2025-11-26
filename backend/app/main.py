# backend/app/main.py
from __future__ import annotations

from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import Optional, List
from datetime import datetime, timedelta
import os

from .db import Base, engine, SessionLocal
from . import models, schemas, crud
from .services.notifier import deliver_alerts
from .services.analytics import metrics as analytics_metrics
from .services.scheduler import start_scheduler

# create tables once
Base.metadata.create_all(bind=engine)

# ensure channels self-register (side-effect import)
from .channels import inapp  # noqa: F401

app = FastAPI(title="Alerting & Notification Platform", version="0.1.0")

# CORS (frontend / postman)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- seed ----------------
def _seed() -> None:
    db = SessionLocal()
    try:
        if not db.query(models.Team).first():
            eng = models.Team(name="Engineering")
            mkt = models.Team(name="Marketing")
            ops = models.Team(name="Operations")
            db.add_all([eng, mkt, ops])
            db.commit()
            db.refresh(eng); db.refresh(mkt); db.refresh(ops)

            users = [
                models.User(name="Alice", team_id=eng.id),
                models.User(name="Bob", team_id=eng.id),
                models.User(name="Carol", team_id=mkt.id),
                models.User(name="Dave", team_id=mkt.id),
                models.User(name="Eve", team_id=ops.id),
                models.User(name="Frank", team_id=ops.id),
            ]
            db.add_all(users)
            db.commit()

        if not db.query(models.Alert).first():
            now = datetime.utcnow()
            sample = models.Alert(
                title="Welcome Alert",
                message="This is a sample org-wide info alert. Snooze to stop reminders for today.",
                severity=models.Severity.info,
                delivery_type=models.DeliveryType.inapp,  # stored as lowercase enum
                start_time=now - timedelta(minutes=1),
                expiry_time=now + timedelta(days=3),
                reminder_enabled=True,
                reminder_frequency_minutes=120,
                org_wide=True,
            )
            db.add(sample)
            db.commit()
    finally:
        db.close()

# ---------------- lifecycle ----------------
@app.on_event("startup")
def on_startup():
    _seed()
    if os.getenv("SCHEDULER_DISABLED", "0") != "1":
        start_scheduler()

from .deps import get_db

# quick health ping
@app.get("/health")
def health():
    return {"ok": True}

# ---------------- Admin APIs ----------------
@app.post("/admin/alerts", response_model=schemas.AlertOut)
def create_alert(data: schemas.AlertCreate, db: Session = Depends(get_db)):
    alert = crud.create_alert(db, data)
    return to_alert_out(alert)

@app.put("/admin/alerts/{alert_id}", response_model=schemas.AlertOut)
def update_alert(alert_id: int, patch: schemas.AlertUpdate, db: Session = Depends(get_db)):
    alert = crud.update_alert(db, alert_id, patch)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    return to_alert_out(alert)

@app.get("/admin/alerts", response_model=List[schemas.AlertOut])
def list_admin_alerts(
    severity: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    audience: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    filters = schemas.AdminAlertListFilter(severity=severity, status=status, audience=audience)
    alerts = crud.list_alerts(db, filters)
    return [to_alert_out(a) for a in alerts]

# ---------------- User APIs ----------------
@app.get("/users", response_model=List[schemas.UserOut])
def list_users(db: Session = Depends(get_db)):
    users = db.query(models.User).all()
    return [schemas.UserOut(id=u.id, name=u.name, team_id=u.team_id) for u in users]

@app.get("/teams", response_model=List[schemas.TeamOut])
def list_teams(db: Session = Depends(get_db)):
    teams = db.query(models.Team).all()
    return [schemas.TeamOut(id=t.id, name=t.name) for t in teams]

@app.get("/user/{user_id}/alerts", response_model=List[schemas.UserAlertOut])
def get_user_alerts(user_id: int, db: Session = Depends(get_db)):
    pairs = crud.list_user_alerts(db, user_id)
    return [
        schemas.UserAlertOut(
            alert=to_alert_out(a),
            preference=to_pref_out(p) if p else None
        )
        for a, p in pairs
    ]

@app.post("/user/{user_id}/alerts/{alert_id}/read", response_model=schemas.PrefOut)
def set_read(user_id: int, alert_id: int, db: Session = Depends(get_db)):
    pref = crud.mark_read(db, alert_id, user_id, True)
    return to_pref_out(pref)

@app.post("/user/{user_id}/alerts/{alert_id}/unread", response_model=schemas.PrefOut)
def set_unread(user_id: int, alert_id: int, db: Session = Depends(get_db)):
    pref = crud.mark_read(db, alert_id, user_id, False)
    return to_pref_out(pref)

@app.post("/user/{user_id}/alerts/{alert_id}/snooze", response_model=schemas.PrefOut)
def snooze_today(user_id: int, alert_id: int, db: Session = Depends(get_db)):
    pref = crud.snooze_today(db, alert_id, user_id)
    return to_pref_out(pref)

# ---------------- Analytics ----------------
@app.get("/analytics", response_model=schemas.AnalyticsOut)
def get_analytics(db: Session = Depends(get_db)):
    return analytics_metrics(db)

# ---------------- Jobs (demo) ----------------
@app.post("/jobs/deliver-now")
def jobs_deliver_now(db: Session = Depends(get_db)):
    count = deliver_alerts(db)
    return {"delivered": count}

# -------- mapping helper: DB enum (lowercase) -> API string (PascalCase) --------
def _delivery_for_api(dt: models.DeliveryType) -> str:
    return {"inapp": "InApp", "email": "Email", "sms": "SMS"}[dt.value]

# ---------------- helpers ----------------
def to_alert_out(a: models.Alert) -> schemas.AlertOut:
    return schemas.AlertOut(
        id=a.id,
        title=a.title,
        message=a.message,
        severity=a.severity.value,
        delivery_type=_delivery_for_api(a.delivery_type),  # <-- important fix
        start_time=a.start_time,
        expiry_time=a.expiry_time,
        reminder_enabled=a.reminder_enabled,
        reminder_frequency_minutes=a.reminder_frequency_minutes,
        org_wide=a.org_wide,
        team_ids=a.team_ids,
        user_ids=a.user_ids,
        archived=a.archived,
    )

def to_pref_out(p: models.UserAlertPreference) -> schemas.PrefOut:
    return schemas.PrefOut(
        alert_id=p.alert_id,
        user_id=p.user_id,
        is_read=p.is_read,
        snoozed_until=p.snoozed_until,
        last_delivered_at=p.last_delivered_at,
        total_delivered=p.total_delivered,
        total_reads=p.total_reads,
    )
