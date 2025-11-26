from __future__ import annotations
from sqlalchemy import (
    Integer, String, DateTime, Enum, Boolean, ForeignKey, Text, JSON, Date,
    UniqueConstraint
)
from sqlalchemy.orm import relationship, Mapped, mapped_column
from datetime import datetime, date
import enum

from .db import Base

# ---------- Enums (robust & case-insensitive for DeliveryType) ----------

class Severity(str, enum.Enum):
    info = "Info"
    warning = "Warning"
    critical = "Critical"


class DeliveryType(str, enum.Enum):
    """
    Stored values are lowercase to match channel registry keys.
    Accepts 'InApp'/'inapp', 'Email'/'email', 'SMS'/'sms' via _missing_().
    """
    inapp = "inapp"
    email = "email"
    sms = "sms"

    @classmethod
    def _missing_(cls, value):  # allows case-insensitive construction
        if isinstance(value, str):
            v = value.strip().lower()
            for m in cls:
                if m.value == v:
                    return m
        return None

# ---------- Core Models ----------

class Team(Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    users = relationship("User", back_populates="team")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    team_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("teams.id"), nullable=True)

    team = relationship("Team", back_populates="users")
    preferences = relationship("UserAlertPreference", back_populates="user")


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[Severity] = mapped_column(Enum(Severity), nullable=False, default=Severity.info)
    # NOTE: default = DeliveryType.inapp (lowercase value)
    delivery_type: Mapped[DeliveryType] = mapped_column(Enum(DeliveryType), nullable=False, default=DeliveryType.inapp)
    start_time: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    expiry_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reminder_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    reminder_frequency_minutes: Mapped[int] = mapped_column(Integer, default=120)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)

    # Visibility
    org_wide: Mapped[bool] = mapped_column(Boolean, default=False)
    team_ids: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)
    user_ids: Mapped[list[int] | None] = mapped_column(JSON, nullable=True)

    deliveries = relationship("NotificationDelivery", back_populates="alert", cascade="all, delete-orphan")
    prefs = relationship("UserAlertPreference", back_populates="alert", cascade="all, delete-orphan")


class NotificationDelivery(Base):
    __tablename__ = "notification_deliveries"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    alert_id: Mapped[int] = mapped_column(Integer, ForeignKey("alerts.id"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    delivery_type: Mapped[DeliveryType] = mapped_column(Enum(DeliveryType), nullable=False, default=DeliveryType.inapp)
    delivered_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    alert = relationship("Alert", back_populates="deliveries")
    user = relationship("User")


class UserAlertPreference(Base):
    __tablename__ = "user_alert_prefs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    alert_id: Mapped[int] = mapped_column(Integer, ForeignKey("alerts.id"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), index=True, nullable=False)

    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    snoozed_until: Mapped[date | None] = mapped_column(Date, nullable=True)

    last_delivered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    total_delivered: Mapped[int] = mapped_column(Integer, default=0)
    total_reads: Mapped[int] = mapped_column(Integer, default=0)

    __table_args__ = (UniqueConstraint('alert_id', 'user_id', name='_alert_user_uc'),)

    alert = relationship("Alert", back_populates="prefs")
    user = relationship("User", back_populates="preferences")
