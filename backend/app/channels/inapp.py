from __future__ import annotations
from sqlalchemy.orm import Session
from ..models import Alert, User, DeliveryType
from .. import crud
from .base import Channel
from .base import ChannelFactory


class InAppChannel(Channel):
    def send(self, db: Session, user: User, alert: Alert) -> None:
        # Simply record a delivery (acts as in-app notification log)
        crud.record_delivery(db, alert_id=alert.id, user_id=user.id, delivery_type=DeliveryType.inapp)

# register
ChannelFactory.register("inapp", InAppChannel)
