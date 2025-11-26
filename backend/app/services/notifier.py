from __future__ import annotations
from sqlalchemy.orm import Session
from sqlalchemy import select, or_
from datetime import datetime, timedelta, date

from ..models import Alert, User, UserAlertPreference, Severity, DeliveryType
from ..channels.base import ChannelFactory
from .visibility import resolve_recipients
from .. import crud
from ..channels import inapp


def is_active_now(alert: Alert, now: datetime) -> bool:
    if alert.archived:
        return False
    if alert.start_time > now:
        return False
    if alert.expiry_time and alert.expiry_time <= now:
        return False
    return True

def should_send_now(pref: UserAlertPreference | None, alert: Alert, now: datetime) -> bool:
    # Snoozed today? skip
    if pref and pref.snoozed_until and pref.snoozed_until >= date.today():
        return False
    if not alert.reminder_enabled:
        return False
    # first-time send
    if not pref or not pref.last_delivered_at:
        return True
    gap = now - pref.last_delivered_at
    return gap >= timedelta(minutes=alert.reminder_frequency_minutes)

def deliver_alerts(db: Session, now: datetime | None = None) -> int:
    """Deliver in-app notifications due at `now`. Returns count sent."""
    now = now or datetime.utcnow()
    sent = 0
    alerts = list(db.scalars(select(Alert)))
    alerts = [a for a in alerts if is_active_now(a, now)]
    for alert in alerts:
        recipients = resolve_recipients(db, alert)
        for user in recipients:
            pref = db.query(UserAlertPreference).filter_by(alert_id=alert.id, user_id=user.id).first()
            if should_send_now(pref, alert, now):
                channel_key = alert.delivery_type.value.lower()
                channel = ChannelFactory.create(channel_key)
                channel.send(db, user, alert)
                sent += 1
    return sent
