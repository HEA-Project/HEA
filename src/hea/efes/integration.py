"""Host-owned lifecycle bridge for integrated EFES I5-I7 outputs.

This adapter persists only explicitly allowlisted immutable result snapshots
and publishes metadata-only events. It never approves or applies proposals.
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from threading import RLock
from typing import Any

from hea.core.contracts import EventContract
from hea.core.events import Event, EventBusError
from hea.core.modules import ModuleContext

from .core.needs import OperationalNeedRunResult
from .core.regulation import RegulationRunResult
from .core.representation import AffectiveRepresentation
from .persistence import EFESStateKind, EFESStatePersistence


class EFESIntegrationError(RuntimeError):
    """Base error for Host-managed EFES integration."""


class EFESIntegrationUnavailableError(EFESIntegrationError):
    """Raised when the adapter is not registered or running."""


class EFESIntegrationPersistenceError(EFESIntegrationError):
    """Raised when an opt-in encrypted state write/restore fails."""


class EFESIntegrationKind(str, Enum):
    AFFECTIVE_REPRESENTATION = "affective_representation"
    REGULATION_RESULT = "regulation_result"
    OPERATIONAL_NEEDS = "operational_needs"


_KIND_TO_STATE = {
    EFESIntegrationKind.AFFECTIVE_REPRESENTATION: EFESStateKind.AFFECTIVE_REPRESENTATION,
    EFESIntegrationKind.REGULATION_RESULT: EFESStateKind.REGULATION_RESULT,
    EFESIntegrationKind.OPERATIONAL_NEEDS: EFESStateKind.OPERATIONAL_NEEDS,
}
_KIND_TO_TYPE = {
    EFESIntegrationKind.AFFECTIVE_REPRESENTATION: AffectiveRepresentation,
    EFESIntegrationKind.REGULATION_RESULT: RegulationRunResult,
    EFESIntegrationKind.OPERATIONAL_NEEDS: OperationalNeedRunResult,
}


@dataclass(frozen=True, slots=True)
class EFESIntegrationReceipt:
    kind: EFESIntegrationKind
    source_ref: str
    accepted_at: datetime
    persisted: bool
    persistence_version: int | None
    event_id: str | None
    subscriber_count: int
    duplicate: bool
    event_delivery_error: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.kind, EFESIntegrationKind):
            raise EFESIntegrationError("receipt kind is invalid")
        if (
            not isinstance(self.source_ref, str) or not self.source_ref
            or len(self.source_ref) > 512
            or any(ord(ch) < 32 or ord(ch) == 127 for ch in self.source_ref)
        ):
            raise EFESIntegrationError("receipt source_ref is invalid")
        if not isinstance(self.accepted_at, datetime) or self.accepted_at.tzinfo is None or self.accepted_at.utcoffset() is None:
            raise EFESIntegrationError("receipt accepted_at must be timezone-aware")
        object.__setattr__(self, "accepted_at", self.accepted_at.astimezone(timezone.utc))
        if not isinstance(self.persisted, bool) or not isinstance(self.duplicate, bool):
            raise EFESIntegrationError("receipt persisted/duplicate flags must be boolean")
        if self.persisted:
            if isinstance(self.persistence_version, bool) or not isinstance(self.persistence_version, int) or self.persistence_version < 1:
                raise EFESIntegrationError("persisted receipt requires a positive persistence version")
        elif self.persistence_version is not None:
            raise EFESIntegrationError("non-persisted receipt cannot claim a persistence version")
        if isinstance(self.subscriber_count, bool) or not isinstance(self.subscriber_count, int) or self.subscriber_count < 0:
            raise EFESIntegrationError("subscriber_count must be a non-negative integer")
        if self.duplicate:
            if self.event_id is not None or self.persisted or self.event_delivery_error is not None:
                raise EFESIntegrationError("duplicate receipts cannot persist or publish an event")
        elif not isinstance(self.event_id, str) or not self.event_id or len(self.event_id) > 128:
            raise EFESIntegrationError("non-duplicate receipt requires an event ID")
        if self.event_delivery_error not in (None, "event_delivery_failed"):
            raise EFESIntegrationError("event delivery error code is invalid")


class EFESIntegrationHostAdapter:
    """Lifecycle-managed I5-I7 result adapter; persistence is opt-in per kind."""

    module_id = "efes.integration"
    module_version = "1.0.0"

    def __init__(
        self,
        *,
        state_persistence: EFESStatePersistence | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if state_persistence is not None and not isinstance(state_persistence, EFESStatePersistence):
            raise TypeError("state_persistence must be EFESStatePersistence or None")
        if clock is not None and not callable(clock):
            raise TypeError("clock must be callable")
        if state_persistence is not None and not any(
            state_persistence.allows(kind) for kind in _KIND_TO_STATE.values()
        ):
            raise EFESIntegrationError(
                "state_persistence must explicitly allow at least one I5-I7 state kind"
            )
        self._state_persistence = state_persistence
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._context: ModuleContext | None = None
        self._running = False
        self._latest: dict[EFESIntegrationKind, object] = {}
        self._lock = RLock()
        self._operation_lock = asyncio.Lock()

    @property
    def event_contracts(self) -> tuple[EventContract, ...]:
        return (
            EventContract(
                "efes.representation.updated",
                required_fields={
                    "representation_id": str,
                    "component_count": int,
                    "stale_count": int,
                    "unavailable_count": int,
                    "unknown_count": int,
                    "generated_at": str,
                },
                max_payload_bytes=1024,
            ),
            EventContract(
                "efes.regulation.proposed",
                required_fields={
                    "policy_id": str,
                    "policy_version": str,
                    "proposal_count": int,
                    "diagnostic_count": int,
                    "evaluated_at": str,
                },
                max_payload_bytes=1024,
            ),
            EventContract(
                "efes.operational.needs_detected",
                required_fields={
                    "provider_id": str,
                    "need_count": int,
                    "diagnostic_count": int,
                    "evaluated_at": str,
                },
                max_payload_bytes=1024,
            ),
        )

    async def start(self, context: ModuleContext) -> None:
        async with self._operation_lock:
            if not isinstance(context, ModuleContext):
                raise TypeError("context must be a ModuleContext")
            with self._lock:
                if self._running:
                    raise EFESIntegrationError("EFES integration adapter is already running")
            restored: dict[EFESIntegrationKind, object] = {}
            if self._state_persistence is not None:
                for integration_kind, state_kind in _KIND_TO_STATE.items():
                    if not self._state_persistence.allows(state_kind):
                        continue
                    try:
                        state = self._state_persistence.load(state_kind)
                    except Exception as exc:
                        raise EFESIntegrationPersistenceError(
                            f"could not restore {integration_kind.value} state"
                        ) from exc
                    if state is not None:
                        expected = _KIND_TO_TYPE[integration_kind]
                        if not isinstance(state, expected):
                            raise EFESIntegrationPersistenceError(
                                f"persisted {integration_kind.value} state has an invalid type"
                            )
                        restored[integration_kind] = state
            with self._lock:
                self._context = context
                self._latest = restored
                self._running = True
            context.logger.info("EFES I5-I7 integration attached to Host")

    async def stop(self) -> None:
        async with self._operation_lock:
            with self._lock:
                self._running = False
                self._context = None
                # In-memory snapshots are released on shutdown; opted-in P10
                # records remain available for an explicit later Host restart.
                self._latest.clear()

    def health(self) -> dict[str, object]:
        with self._lock:
            return {
                "configured": True,
                "running": self._running,
                "state_persistence": self._state_persistence is not None,
                "persisted_kinds": tuple(
                    kind.value for kind, state_kind in _KIND_TO_STATE.items()
                    if self._state_persistence is not None and self._state_persistence.allows(state_kind)
                ),
                "latest_snapshots": len(self._latest),
                "proposal_execution_enabled": False,
            }

    def latest(self, kind: EFESIntegrationKind) -> object | None:
        if not isinstance(kind, EFESIntegrationKind):
            raise TypeError("kind must be EFESIntegrationKind")
        with self._lock:
            self._require_running_locked()
            return self._latest.get(kind)

    async def submit_representation(self, state: AffectiveRepresentation) -> EFESIntegrationReceipt:
        if not isinstance(state, AffectiveRepresentation):
            raise TypeError("state must be AffectiveRepresentation")
        from .core.representation import RepresentationAvailability
        counts = {
            "component_count": len(state.components),
            "stale_count": sum(x.availability is RepresentationAvailability.STALE for x in state.components),
            "unavailable_count": sum(x.availability is RepresentationAvailability.UNAVAILABLE for x in state.components),
            "unknown_count": sum(x.evidence_status.value == "unknown" for x in state.components),
        }
        return await self._submit(
            EFESIntegrationKind.AFFECTIVE_REPRESENTATION,
            state,
            source_ref=state.representation_id,
            event_type="efes.representation.updated",
            event_payload={"representation_id": state.representation_id, **counts,
                           "generated_at": state.generated_at.isoformat()},
        )

    async def submit_regulation_result(self, state: RegulationRunResult) -> EFESIntegrationReceipt:
        if not isinstance(state, RegulationRunResult):
            raise TypeError("state must be RegulationRunResult")
        source_ref = f"regulation-run:{state.policy_id}:{state.policy_version}:{state.evaluated_at.isoformat()}"
        return await self._submit(
            EFESIntegrationKind.REGULATION_RESULT,
            state,
            source_ref=source_ref,
            event_type="efes.regulation.proposed",
            event_payload={
                "policy_id": state.policy_id,
                "policy_version": state.policy_version,
                "proposal_count": len(state.proposals),
                "diagnostic_count": len(state.diagnostics),
                "evaluated_at": state.evaluated_at.isoformat(),
            },
        )

    async def submit_operational_needs(self, state: OperationalNeedRunResult) -> EFESIntegrationReceipt:
        if not isinstance(state, OperationalNeedRunResult):
            raise TypeError("state must be OperationalNeedRunResult")
        source_ref = f"operational-needs:{state.provider_id}:{state.evaluated_at.isoformat()}"
        return await self._submit(
            EFESIntegrationKind.OPERATIONAL_NEEDS,
            state,
            source_ref=source_ref,
            event_type="efes.operational.needs_detected",
            event_payload={
                "provider_id": state.provider_id,
                "need_count": len(state.needs),
                "diagnostic_count": len(state.diagnostics),
                "evaluated_at": state.evaluated_at.isoformat(),
            },
        )

    async def _submit(
        self,
        kind: EFESIntegrationKind,
        state: object,
        *,
        source_ref: str,
        event_type: str,
        event_payload: dict[str, Any],
    ) -> EFESIntegrationReceipt:
        async with self._operation_lock:
            with self._lock:
                context = self._require_running_locked()
                if self._latest.get(kind) == state:
                    return EFESIntegrationReceipt(
                        kind, source_ref, self._now(), False, None, None, 0, True, None,
                    )
            persisted = False
            persistence_version = None
            state_kind = _KIND_TO_STATE[kind]
            if (
                self._state_persistence is not None
                and self._state_persistence.allows(state_kind)
            ):
                try:
                    receipt = self._state_persistence.save(state_kind, state)
                except Exception as exc:
                    raise EFESIntegrationPersistenceError(
                        f"could not persist {kind.value} state"
                    ) from exc
                persisted = True
                persistence_version = receipt.version
            with self._lock:
                self._latest[kind] = state
            event = Event.create(
                event_type,
                event_payload,
                producer=self.module_id,
                sensitivity="INTERNAL",
            )
            delivery_error = None
            subscriber_count = 0
            try:
                subscriber_count = await context.event_bus.publish(event)
            except EventBusError:
                delivery_error = "event_delivery_failed"
                context.logger.warning(
                    "EFES integration state accepted but metadata event delivery failed",
                    extra={"event_type": event_type, "state_kind": kind.value},
                )
            return EFESIntegrationReceipt(
                kind, source_ref, self._now(), persisted, persistence_version,
                event.event_id, subscriber_count, False, delivery_error,
            )

    def _require_running_locked(self) -> ModuleContext:
        if not self._running or self._context is None:
            raise EFESIntegrationUnavailableError(
                "EFES integration is unavailable unless its Host module is RUNNING"
            )
        return self._context

    def _now(self) -> datetime:
        value = self._clock()
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            raise EFESIntegrationError("Host clock must return a timezone-aware datetime")
        return value.astimezone(timezone.utc)
