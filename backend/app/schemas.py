from __future__ import annotations
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List, Literal
from datetime import datetime, date

class TeamOut(BaseModel):
    id: int
    name: str

class UserOut(BaseModel):
    id: int
    name: str
    team_id: int | None = None

class AlertBase(BaseModel):
    title: str
    message: str
    severity: Literal["Info", "Warning", "Critical"] = "Info"
    delivery_type: Literal["InApp", "Email", "SMS"] = "InApp"
    start_time: datetime
    expiry_time: Optional[datetime] = None
    reminder_enabled: bool = True
    reminder_frequency_minutes: int = 120

    # visibility
    org_wide: bool = False
    team_ids: Optional[List[int]] = None
    user_ids: Optional[List[int]] = None

class AlertCreate(AlertBase):
    pass

class AlertUpdate(BaseModel):
    title: Optional[str] = None
    message: Optional[str] = None
    severity: Optional[Literal["Info", "Warning", "Critical"]] = None
    delivery_type: Optional[Literal["InApp", "Email", "SMS"]] = None
    start_time: Optional[datetime] = None
    expiry_time: Optional[datetime] = None
    reminder_enabled: Optional[bool] = None
    reminder_frequency_minutes: Optional[int] = None
    org_wide: Optional[bool] = None
    team_ids: Optional[List[int] | None] = None
    user_ids: Optional[List[int] | None] = None
    archived: Optional[bool] = None

class AlertOut(AlertBase):
    id: int
    archived: bool = False

class DeliveryOut(BaseModel):
    id: int
    alert_id: int
    user_id: int
    delivery_type: str
    delivered_at: datetime

class PrefOut(BaseModel):
    alert_id: int
    user_id: int
    is_read: bool
    snoozed_until: date | None
    last_delivered_at: datetime | None
    total_delivered: int
    total_reads: int

class UserAlertOut(BaseModel):
    alert: AlertOut
    preference: PrefOut | None = None

class AdminAlertListFilter(BaseModel):
    severity: Optional[Literal["Info", "Warning", "Critical"]] = None
    status: Optional[Literal["active", "expired", "archived"]] = None
    audience: Optional[Literal["org", "team", "user"]] = None

class AnalyticsOut(BaseModel):
    total_alerts: int
    delivered_count: int
    read_count: int
    snoozed_by_alert: list[dict]  # {alert_id, snoozed_count}
    by_severity: list[dict]       # {severity, count}
