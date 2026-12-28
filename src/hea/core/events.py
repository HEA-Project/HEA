"""Typed asynchronous event bus with bounded subscriber queues."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Any
from uuid import uuid4


class EventBusError(RuntimeError):
    """Base exception for event bus failures."""


class EventQueueFull(EventBusError):
    """Raised when a subscriber cannot accept an event within the timeout."""


class EventBusClosed(EventBusError):
    """Raised when publishing to a stopped event bus."""


@dataclass(frozen=True, slots=True)
class Event:
    event_type: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    schema_version: int = 1
    event_id: str = field(default_factory=lambda: str(uuid4()))
    occurred_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    producer: str = "host"
    correlation_id: str = field(default_factory=lambda: str(uuid4()))
    sensitivity: str = "INTERNAL"

    def __post_init__(self) -> None:
        if not isinstance(self.event_type, str) or not self.event_type.strip():
            raise ValueError("event_type must be a non-empty string")
        if not isinstance(self.schema_version, int) or isinstance(self.schema_version, bool) or self.schema_version < 1:
            raise ValueError("schema_version must be a positive integer")
        if self.occurred_at.tzinfo is None:
            raise ValueError("occurred_at must be timezone-aware")
        if self.sensitivity not in {"PUBLIC", "INTERNAL", "PRIVATE", "SECRET"}:
            raise ValueError("Unsupported event sensitivity")
        if not isinstance(self.payload, Mapping):
            raise ValueError("payload must be a mapping")
        # Copy to prevent the caller from replacing top-level values after publication.
        object.__setattr__(self, "payload", MappingProxyType(dict(self.payload)))

    @classmethod
    def create(
        cls,
        event_type: str,
        payload: Mapping[str, Any] | None = None,
        *,
        producer: str = "host",
        correlation_id: str | None = None,
        sensitivity: str = "INTERNAL",
    ) -> "Event":
        return cls(
            event_type=event_type,
            payload=payload or {},
            producer=producer,
            correlation_id=correlation_id or str(uuid4()),
            sensitivity=sensitivity,
        )


class Subscription(AsyncIterator[Event]):
    """A bounded subscription to one or more event types."""

    def __init__(self, bus: "EventBus", event_types: frozenset[str] | None, capacity: int) -> None:
        self._bus = bus
        self.event_types = event_types
        self._queue: asyncio.Queue[Event | None] = asyncio.Queue(maxsize=capacity)
        self._closed = False

    async def get(self) -> Event:
        # Drain already-published events after close, then terminate deterministically.
        if self._closed and self._queue.empty():
            raise EventBusClosed("Subscription is closed")
        item = await self._queue.get()
        if item is None:
            raise EventBusClosed("Subscription is closed")
        return item

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        await self._bus.unsubscribe(self)
        # Wake a task blocked on get without waiting for queue capacity.
        try:
            self._queue.put_nowait(None)
        except asyncio.QueueFull:
            pass

    def __aiter__(self) -> "Subscription":
        return self

    async def __anext__(self) -> Event:
        try:
            return await self.get()
        except EventBusClosed:
            raise StopAsyncIteration from None


class EventBus:
    """Fan-out event bus. A slow subscriber applies bounded backpressure."""

    def __init__(self, *, queue_capacity: int = 128, publish_timeout_seconds: float = 1.0, contracts=None) -> None:
        if queue_capacity < 1:
            raise ValueError("queue_capacity must be >= 1")
        if publish_timeout_seconds <= 0:
            raise ValueError("publish_timeout_seconds must be > 0")
        self._queue_capacity = queue_capacity
        self._publish_timeout = publish_timeout_seconds
        self._contracts = contracts
        self._subscriptions: list[Subscription] = []
        self._started = False
        self._closed = False
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        async with self._lock:
            if self._closed:
                raise EventBusClosed("A closed EventBus cannot be restarted")
            self._started = True

    async def subscribe(self, event_types: set[str] | frozenset[str] | None = None) -> Subscription:
        if event_types is not None and any(not item.strip() for item in event_types):
            raise ValueError("event type filters cannot contain empty names")
        async with self._lock:
            if not self._started or self._closed:
                raise EventBusClosed("EventBus is not running")
            subscription = Subscription(self, frozenset(event_types) if event_types is not None else None, self._queue_capacity)
            self._subscriptions.append(subscription)
            return subscription

    async def publish(self, event: Event) -> int:
        if not isinstance(event, Event):
            raise TypeError("publish expects an Event instance")
        async with self._lock:
            if not self._started or self._closed:
                raise EventBusClosed("EventBus is not running")
            if self._contracts is not None:
                self._contracts.validate_event(event)
            targets = [sub for sub in self._subscriptions if sub.event_types is None or event.event_type in sub.event_types]

        delivered = 0
        for subscriber in targets:
            try:
                await asyncio.wait_for(subscriber._queue.put(event), timeout=self._publish_timeout)
            except TimeoutError as exc:
                raise EventQueueFull(f"Subscriber queue full for event {event.event_type}") from exc
            delivered += 1
        return delivered

    async def unsubscribe(self, subscription: Subscription) -> None:
        async with self._lock:
            if subscription in self._subscriptions:
                self._subscriptions.remove(subscription)

    async def close(self) -> None:
        async with self._lock:
            if self._closed:
                return
            self._closed = True
            self._started = False
            subscriptions = list(self._subscriptions)
            self._subscriptions.clear()
        for subscription in subscriptions:
            subscription._closed = True
            try:
                subscription._queue.put_nowait(None)
            except asyncio.QueueFull:
                # Existing events remain readable; a consumer can close once drained.
                pass
