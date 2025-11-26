from __future__ import annotations
from sqlalchemy.orm import Session
from sqlalchemy import select, func, or_
from datetime import datetime, date
from typing import Iterable

from . import models, schemas


# -------- helpers --------
def _coerce_severity(val: str | None):
    if val is None:
        return None
    # Accept "Info"/"info" etc.
    return models.Severity(val.capitalize())

def _coerce_delivery(val: str | None):
    if val is None:
        return None
    # DeliveryType._missing_ handles case-insensitive values
    return models.DeliveryType(val)


# -------- CRUD --------
def create_alert(db: Session, data: schemas.AlertCreate) -> models.Alert:
    """Create alert with safe enum coercion and rollback on error."""
    try:
        alert = models.Alert(
            title=data.title,
            message=data.message,
            severity=_coerce_severity(data.severity) or models.Severity.info,
            delivery_type=_coerce_delivery(data.delivery_type) or models.DeliveryType.inapp,
            start_time=data.start_time,
            expiry_time=data.expiry_time,
            reminder_enabled=data.reminder_enabled,
            reminder_frequency_minutes=data.reminder_frequency_minutes,
            org_wide=data.org_wide,
            team_ids=data.team_ids or None,
            user_ids=data.user_ids or None,
        )
        db.add(alert)
        db.commit()
        db.refresh(alert)
        return alert
    except Exception:
        db.rollback()
        raise


def update_alert(db: Session, alert_id: int, patch: schemas.AlertUpdate) -> models.Alert | None:
    """Partial update with enum coercion and rollback on error."""
    alert = db.get(models.Alert, alert_id)
    if not alert:
        return None

    try:
        data = patch.model_dump(exclude_unset=True)

        if "severity" in data:
            data["severity"] = _coerce_severity(data["severity"])
        if "delivery_type" in data:
            data["delivery_type"] = _coerce_delivery(data["delivery_type"])

        for field, value in data.items():
            setattr(alert, field, value)

        db.commit()
        db.refresh(alert)
        return alert
    except Exception:
        db.rollback()
        raise


def list_alerts(db: Session, filters: schemas.AdminAlertListFilter | None = None) -> list[models.Alert]:
    """Admin list with proper active/expired/archived semantics."""
    stmt = select(models.Alert)
    if filters:
        if filters.severity:
            stmt = stmt.where(models.Alert.severity == _coerce_severity(filters.severity))
        if filters.status:
            now = datetime.utcnow()
            if filters.status == "active":
                stmt = stmt.where(
                    models.Alert.archived == False,
                    models.Alert.start_time <= now,
                    or_(models.Alert.expiry_time == None, models.Alert.expiry_time > now),
                )
            elif filters.status == "expired":
                # FIX: consider expired only if expired_at <= now OR archived
                stmt = stmt.where(
                    or_(
                        models.Alert.archived == True,
                        models.Alert.expiry_time.is_not(None) & (models.Alert.expiry_time <= now),
                    )
                )
            elif filters.status == "archived":
                stmt = stmt.where(models.Alert.archived == True)
        if filters.audience:
            if filters.audience == "org":
                stmt = stmt.where(models.Alert.org_wide == True)
            elif filters.audience == "team":
                stmt = stmt.where(models.Alert.team_ids.is_not(None))
            elif filters.audience == "user":
                stmt = stmt.where(models.Alert.user_ids.is_not(None))
    stmt = stmt.order_by(models.Alert.id.desc())
    return list(db.scalars(stmt))


def get_active_alerts_for_user(db: Session, user_id: int) -> list[models.Alert]:
    """Return alerts that are currently active and visible to the user."""
    now = datetime.utcnow()
    user = db.get(models.User, user_id)
    if not user:
        return []

    alerts: list[models.Alert] = []

    # org-wide
    stmt_org = select(models.Alert).where(
        models.Alert.archived == False,
        models.Alert.start_time <= now,
        or_(models.Alert.expiry_time == None, models.Alert.expiry_time > now),
        models.Alert.org_wide == True,
    )
    alerts += list(db.scalars(stmt_org))

    # team scoped
    if user.team_id is not None:
        stmt_team = select(models.Alert).where(
            models.Alert.archived == False,
            models.Alert.start_time <= now,
            or_(models.Alert.expiry_time == None, models.Alert.expiry_time > now),
            models.Alert.team_ids.is_not(None),
        )
        for a in db.scalars(stmt_team):
            if a.team_ids and user.team_id in a.team_ids:
                alerts.append(a)

    # user scoped
    stmt_user = select(models.Alert).where(
        models.Alert.archived == False,
        models.Alert.start_time <= now,
        or_(models.Alert.expiry_time == None, models.Alert.expiry_time > now),
        models.Alert.user_ids.is_not(None),
    )
    for a in db.scalars(stmt_user):
        if a.user_ids and user_id in a.user_ids:
            alerts.append(a)

    # de-duplicate
    return list({a.id: a for a in alerts}.values())


def get_or_create_pref(db: Session, alert_id: int, user_id: int) -> models.UserAlertPreference:
    stmt = select(models.UserAlertPreference).where(
        models.UserAlertPreference.alert_id == alert_id,
        models.UserAlertPreference.user_id == user_id,
    )
    pref = db.scalars(stmt).first()
    if pref:
        return pref
    try:
        pref = models.UserAlertPreference(alert_id=alert_id, user_id=user_id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
        return pref
    except Exception:
        db.rollback()
        raise


def mark_read(db: Session, alert_id: int, user_id: int, is_read: bool = True) -> models.UserAlertPreference:
    pref = get_or_create_pref(db, alert_id, user_id)
    try:
        pref.is_read = is_read
        if is_read:
            pref.total_reads += 1
        db.commit()
        db.refresh(pref)
        return pref
    except Exception:
        db.rollback()
        raise


def snooze_today(db: Session, alert_id: int, user_id: int) -> models.UserAlertPreference:
    pref = get_or_create_pref(db, alert_id, user_id)
    try:
        pref.snoozed_until = date.today()
        db.commit()
        db.refresh(pref)
        return pref
    except Exception:
        db.rollback()
        raise


def record_delivery(db: Session, alert_id: int, user_id: int, delivery_type: models.DeliveryType) -> models.NotificationDelivery:
    try:
        delivery = models.NotificationDelivery(
            alert_id=alert_id, user_id=user_id, delivery_type=delivery_type
        )
        db.add(delivery)
        pref = get_or_create_pref(db, alert_id, user_id)
        pref.last_delivered_at = delivery.delivered_at
        pref.total_delivered += 1
        db.commit()
        db.refresh(delivery)
        return delivery
    except Exception:
        db.rollback()
        raise


def list_user_alerts(db: Session, user_id: int):
    alerts = get_active_alerts_for_user(db, user_id)
    results: list[tuple[models.Alert, models.UserAlertPreference | None]] = []
    for a in alerts:
        pref = db.query(models.UserAlertPreference).filter_by(alert_id=a.id, user_id=user_id).first()
        results.append((a, pref))
    return results
