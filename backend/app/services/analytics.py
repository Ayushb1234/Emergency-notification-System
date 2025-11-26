from __future__ import annotations
from sqlalchemy.orm import Session
from sqlalchemy import select, func
from ..models import Alert, NotificationDelivery, UserAlertPreference, Severity

def metrics(db: Session) -> dict:
    total_alerts = db.scalar(select(func.count(Alert.id))) or 0
    delivered_count = db.scalar(select(func.count(NotificationDelivery.id))) or 0
    read_count = db.scalar(select(func.sum(UserAlertPreference.total_reads))) or 0

    # snoozed per alert
    rows = db.execute(
        select(UserAlertPreference.alert_id, func.count().label("cnt"))
        .where(UserAlertPreference.snoozed_until.is_not(None))
        .group_by(UserAlertPreference.alert_id)
    ).all()
    snoozed_by_alert = [{"alert_id": a, "snoozed_count": c} for a, c in rows]

    # by severity
    rows2 = db.execute(
        select(Alert.severity, func.count().label("cnt")).group_by(Alert.severity)
    ).all()
    by_severity = [{"severity": s.value, "count": c} for s, c in rows2]

    return {
        "total_alerts": total_alerts,
        "delivered_count": delivered_count,
        "read_count": read_count,
        "snoozed_by_alert": snoozed_by_alert,
        "by_severity": by_severity,
    }
