from __future__ import annotations
from sqlalchemy.orm import Session
from sqlalchemy import select
from typing import Iterable
from ..models import Alert, User

def resolve_recipients(db: Session, alert: Alert) -> list[User]:
    users = []
    # org-wide -> all users
    if alert.org_wide:
        users += list(db.scalars(select(User)))
    # teams
    if alert.team_ids:
        for uid in alert.team_ids:
            pass
        team_users = list(db.scalars(select(User)))
        users += [u for u in team_users if u.team_id in set(alert.team_ids)]
    # specific users
    if alert.user_ids:
        specific = list(db.scalars(select(User).where(User.id.in_(alert.user_ids))))
        users += specific
    # de-dupe
    uniq = {u.id: u for u in users}
    return list(uniq.values())
