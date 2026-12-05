"""Failure-isolated in-process domain events."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from kairos.observability import get_logger


@dataclass(frozen=True)
class DomainEvent:
    name: str
    payload: dict[str, Any]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Callable[[DomainEvent], None]]] = {}

    def subscribe(self, name: str, handler: Callable[[DomainEvent], None]) -> None:
        self._handlers.setdefault(name, []).append(handler)

    def publish(self, event: DomainEvent) -> None:
        for handler in self._handlers.get(event.name, []):
            try:
                handler(event)
            except Exception:
                get_logger(__name__).exception("event handler failed", fields={"event": event.name})


bus = EventBus()  # the process-wide bus
