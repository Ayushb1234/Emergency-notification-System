from __future__ import annotations
from abc import ABC, abstractmethod
from sqlalchemy.orm import Session
from ..models import Alert, User

class Channel(ABC):
    @abstractmethod
    def send(self, db: Session, user: User, alert: Alert) -> None:
        ...

class ChannelFactory:
    _registry = {}

    @classmethod
    def register(cls, key: str, impl: type[Channel]):
        cls._registry[key.lower()] = impl

    @classmethod
    def create(cls, key: str) -> Channel:
        impl = cls._registry.get(key.lower())
        if not impl:
            raise ValueError(f"Unknown channel: {key}")
        return impl()
