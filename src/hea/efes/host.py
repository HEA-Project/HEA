"""Host-owned, capability-authorized integration for EFES proposal reviews.

The adapter exposes only proposal submission, inspection status and expiry.
It never creates ACP candidates, grants arbitrary capabilities or executes work.
Reviewer credentials are short-lived in-memory bearer tokens; applications must
deliver them only to the authenticated principal they are issued for.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from collections.abc import Callable
import math
import re
from secrets import token_urlsafe
from threading import RLock

from hea.core.contracts import EventContract
from hea.core.events import Event, EventBusError
from hea.core.modules import ModuleContext
from hea.security.capabilities import Capability, PermissionGate

from .core.arbitration import ArbitrationResult
from .core.proposals import (
    ProposalInbox,
    ProposalInboxSnapshot,
    ProposalInboxSubmission,
    ProposalReviewStatus,
)
from .persistence import (
    EFESStateKind,
    EFESStatePersistence,
)

_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_REVIEW_ACTION = "efes.proposal.review"
_MAX_REVIEWER_CREDENTIALS = 64
_MAX_REVIEWER_TTL_SECONDS = 86_400


class ProposalHostIntegrationError(RuntimeError):
    """Base error for the Host-owned EFES proposal integration."""


class ProposalReviewerAuthorizationError(ProposalHostIntegrationError):
    """Raised when a reviewer credential is absent, invalid or unauthorized."""


class ProposalHostPersistenceError(ProposalHostIntegrationError):
    """Raised when durable proposal inbox state cannot be loaded or committed."""


def _safe_id(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise ProposalHostIntegrationError(f"{field_name} must be a safe identifier")
    return value


def _aware_utc(value: object, field_name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ProposalHostIntegrationError(f"{field_name} must be timezone-aware")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class ProposalReviewerCredential:
    """Short-lived bearer credential; the token is intentionally hidden in repr."""

    inbox_id: str
    reviewer_id: str
    expires_at: datetime
    token: str = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "inbox_id", _safe_id(self.inbox_id, "inbox_id"))
        object.__setattr__(self, "reviewer_id", _safe_id(self.reviewer_id, "reviewer_id"))
        object.__setattr__(self, "expires_at", _aware_utc(self.expires_at, "expires_at"))
        if (
            not isinstance(self.token, str)
            or not 40 <= len(self.token) <= 128
            or not self.token.isascii()
            or not all(ch.isalnum() or ch in "-_" for ch in self.token)
        ):
            raise ProposalReviewerAuthorizationError("reviewer token has an invalid format")


@dataclass(frozen=True, slots=True)
class _ReviewerGrant:
    reviewer_id: str
    capability_id: str
    expires_at: datetime


class ProposalInboxHostAdapter:
    """Lifecycle-managed bridge from Host APIs to the review-only P7 inbox."""

    module_id = "efes.proposal_inbox"
    module_version = "1.0.0"

    def __init__(
        self,
        inbox: ProposalInbox,
        permission_gate: PermissionGate,
        *,
        clock: Callable[[], datetime] | None = None,
        state_persistence: EFESStatePersistence | None = None,
    ) -> None:
        if not isinstance(inbox, ProposalInbox):
            raise TypeError("inbox must be a ProposalInbox")
        if not isinstance(permission_gate, PermissionGate):
            raise TypeError("permission_gate must be a PermissionGate")
        if clock is not None and not callable(clock):
            raise TypeError("clock must be a callable returning a timezone-aware datetime")
        if state_persistence is not None and not isinstance(
            state_persistence, EFESStatePersistence
        ):
            raise TypeError("state_persistence must be an EFESStatePersistence or None")
        if state_persistence is not None and not state_persistence.allows(
            EFESStateKind.PROPOSAL_INBOX
        ):
            raise ProposalHostIntegrationError(
                "state_persistence allowlist must include proposal_inbox"
            )
        self._inbox = inbox
        self._permission_gate = permission_gate
        self._clock = clock if clock is not None else (lambda: datetime.now(timezone.utc))
        self._state_persistence = state_persistence
        self._context: ModuleContext | None = None
        self._running = False
        self._grants: dict[str, _ReviewerGrant] = {}
        # Async operations serialize complete Host workflows; the RLocks also
        # protect synchronous inspection/credential APIs called from threads.
        self._operation_lock = asyncio.Lock()
        self._transaction_lock = RLock()
        self._state_lock = RLock()
        self._grants_lock = RLock()

    @property
    def event_contracts(self) -> tuple[EventContract, ...]:
        return (
            EventContract(
                "efes.proposal.submitted",
                required_fields={
                    "inbox_id": str,
                    "policy_id": str,
                    "policy_version": str,
                    "added_count": int,
                    "duplicate_count": int,
                    "expired_count": int,
                },
                max_payload_bytes=1024,
            ),
            EventContract(
                "efes.proposal.reviewed",
                required_fields={
                    "inbox_id": str,
                    "tendency_id": str,
                    "status": str,
                    "reviewer_id": str,
                    "reviewed_at": str,
                },
                max_payload_bytes=1024,
            ),
            EventContract(
                "efes.proposal.expired",
                required_fields={
                    "inbox_id": str,
                    "expired_count": int,
                    "refreshed_at": str,
                },
                max_payload_bytes=512,
            ),
        )

    async def start(self, context: ModuleContext) -> None:
        async with self._operation_lock:
            with self._transaction_lock:
                with self._state_lock:
                    if self._running:
                        raise ProposalHostIntegrationError(
                            "proposal inbox adapter is already running"
                        )
                if not isinstance(context, ModuleContext):
                    raise TypeError("context must be a ModuleContext")
                if self._state_persistence is not None:
                    try:
                        snapshot = self._state_persistence.load(
                            EFESStateKind.PROPOSAL_INBOX
                        )
                        if snapshot is not None:
                            if not isinstance(snapshot, ProposalInboxSnapshot):
                                raise ProposalHostPersistenceError(
                                    "persisted proposal inbox data has an invalid type"
                                )
                            self._inbox.restore(snapshot)
                    except ProposalHostPersistenceError:
                        raise
                    except Exception as exc:
                        raise ProposalHostPersistenceError(
                            "could not restore persisted proposal inbox state"
                        ) from exc
                with self._state_lock:
                    self._context = context
                    self._running = True
            context.logger.info("EFES proposal inbox attached to Host")

    async def stop(self) -> None:
        async with self._operation_lock:
            failures: list[Exception] = []
            with self._transaction_lock:
                with self._state_lock:
                    self._running = False
                    self._context = None
                with self._grants_lock:
                    for digest, grant in tuple(self._grants.items()):
                        try:
                            self._permission_gate.revoke(
                                grant.capability_id, authorized_by="host"
                            )
                        except Exception as exc:
                            failures.append(exc)
                        finally:
                            self._grants.pop(digest, None)
            if failures:
                raise ProposalHostIntegrationError(
                    f"failed to revoke {len(failures)} reviewer capability(s) during shutdown"
                ) from failures[0]

    def health(self) -> dict[str, object]:
        with self._transaction_lock:
            with self._state_lock:
                running = self._running
            pending = len(self._inbox.list_pending())
            with self._grants_lock:
                grant_count = len(self._grants)
            return {
                "configured": True,
                "running": running,
                "pending": pending,
                "reviewer_credentials": grant_count,
                "max_pending": self._inbox.config.max_pending,
                "max_reviewer_credentials": _MAX_REVIEWER_CREDENTIALS,
                "state_persistence": self._state_persistence is not None,
            }

    def grant_reviewer(
        self,
        reviewer_id: str,
        *,
        ttl_seconds: float = 3_600,
    ) -> ProposalReviewerCredential:
        """Grant a bounded review capability and return its one-time bearer token.

        This administrative method must only be called by trusted Host-owner
        code. The token must be delivered over an authenticated application
        channel to the intended reviewer.
        """
        safe_reviewer = _safe_id(reviewer_id, "reviewer_id")
        if (
            isinstance(ttl_seconds, bool)
            or not isinstance(ttl_seconds, (int, float))
            or not math.isfinite(ttl_seconds)
            or not 1 <= ttl_seconds <= _MAX_REVIEWER_TTL_SECONDS
        ):
            raise ProposalHostIntegrationError(
                f"ttl_seconds must be finite and within [1, {_MAX_REVIEWER_TTL_SECONDS}]"
            )

        with self._transaction_lock, self._grants_lock:
            self._prune_expired_grants()
            if len(self._grants) >= _MAX_REVIEWER_CREDENTIALS:
                raise ProposalHostIntegrationError(
                    "reviewer credential capacity would be exceeded"
                )
            if any(
                grant.reviewer_id == safe_reviewer
                for grant in self._grants.values()
            ):
                raise ProposalHostIntegrationError(
                    "reviewer already has an active credential"
                )

            issued_at = self._now()
            expires_at = issued_at + timedelta(seconds=float(ttl_seconds))
            capability = Capability(
                subject=safe_reviewer,
                action=_REVIEW_ACTION,
                resource=self._resource,
                expires_at=expires_at,
                issuer="host",
                issued_at=issued_at,
            )
            self._permission_gate.grant(capability, authorized_by="host")

            token = token_urlsafe(32)
            digest = sha256(token.encode("ascii")).hexdigest()
            self._grants[digest] = _ReviewerGrant(
                reviewer_id=safe_reviewer,
                capability_id=capability.capability_id,
                expires_at=expires_at,
            )
            return ProposalReviewerCredential(
                inbox_id=self._inbox.config.inbox_id,
                reviewer_id=safe_reviewer,
                expires_at=expires_at,
                token=token,
            )

    def revoke_reviewer(self, credential: ProposalReviewerCredential) -> bool:
        with self._transaction_lock, self._grants_lock:
            digest, grant = self._find_grant(credential)
            if grant is None:
                return False
            self._grants.pop(digest, None)
            return self._permission_gate.revoke(
                grant.capability_id, authorized_by="host"
            )

    async def submit(self, result: ArbitrationResult) -> ProposalInboxSubmission:
        async with self._operation_lock:
            with self._transaction_lock:
                self._require_running()
                before = (
                    self._inbox.snapshot()
                    if self._state_persistence is not None
                    else None
                )
                receipt = self._inbox.submit(result, submitted_at=self._now())
                if self._state_persistence is not None and receipt.added_entry_ids:
                    self._commit_inbox(before)
            await self._emit(
                "efes.proposal.submitted",
                {
                    "inbox_id": receipt.inbox_id,
                    "policy_id": result.policy_id,
                    "policy_version": result.policy_version,
                    "added_count": len(receipt.added_entry_ids),
                    "duplicate_count": len(receipt.duplicate_tendency_ids),
                    "expired_count": len(receipt.expired_tendency_ids),
                },
            )
            return receipt

    def list_entries(
        self, *, status: ProposalReviewStatus | None = None
    ):
        with self._transaction_lock:
            self._require_running()
            return self._inbox.list_entries(status=status)

    async def review(
        self,
        tendency_id: str,
        *,
        credential: ProposalReviewerCredential,
        status: ProposalReviewStatus,
    ):
        async with self._operation_lock:
            with self._transaction_lock:
                self._require_running()
                reviewer_id = self._authorize_reviewer(credential)
                before = (
                    self._inbox.snapshot()
                    if self._state_persistence is not None
                    else None
                )
                entry = self._inbox.review(
                    tendency_id,
                    status=status,
                    reviewer_id=reviewer_id,
                    reviewed_at=self._now(),
                )
                if self._state_persistence is not None:
                    self._commit_inbox(before)
            await self._emit(
                "efes.proposal.reviewed",
                {
                    "inbox_id": self._inbox.config.inbox_id,
                    "tendency_id": entry.tendency_id,
                    "status": entry.status.value,
                    "reviewer_id": reviewer_id,
                    "reviewed_at": entry.reviewed_at.isoformat(),
                },
            )
            return entry

    async def refresh_expired(self) -> tuple[str, ...]:
        async with self._operation_lock:
            with self._transaction_lock:
                self._require_running()
                timestamp = self._now()
                before = (
                    self._inbox.snapshot()
                    if self._state_persistence is not None
                    else None
                )
                expired = self._inbox.refresh_expired(at=timestamp)
                if expired and self._state_persistence is not None:
                    self._commit_inbox(before)
            if expired:
                await self._emit(
                    "efes.proposal.expired",
                    {
                        "inbox_id": self._inbox.config.inbox_id,
                        "expired_count": len(expired),
                        "refreshed_at": timestamp.isoformat(),
                    },
                )
            return expired

    def _commit_inbox(self, before: ProposalInboxSnapshot | None) -> None:
        assert self._state_persistence is not None
        assert before is not None
        try:
            self._state_persistence.save(
                EFESStateKind.PROPOSAL_INBOX,
                self._inbox.snapshot(),
            )
        except Exception as exc:
            try:
                self._inbox.restore(before, replace=True)
            except Exception as rollback_exc:
                raise ProposalHostPersistenceError(
                    "proposal inbox persistence failed and the in-memory rollback also failed"
                ) from rollback_exc
            raise ProposalHostPersistenceError(
                "could not persist proposal inbox state"
            ) from exc

    @property
    def _resource(self) -> str:
        return f"efes.proposal-inbox:{self._inbox.config.inbox_id}"

    def _require_running(self) -> ModuleContext:
        with self._state_lock:
            if not self._running or self._context is None:
                raise ProposalHostIntegrationError(
                    "EFES proposal inbox is unavailable unless its Host module is RUNNING"
                )
            return self._context

    def _find_grant(
        self,
        credential: ProposalReviewerCredential,
    ) -> tuple[str, _ReviewerGrant | None]:
        if not isinstance(credential, ProposalReviewerCredential):
            raise ProposalReviewerAuthorizationError(
                "a valid reviewer credential is required"
            )
        if credential.inbox_id != self._inbox.config.inbox_id:
            raise ProposalReviewerAuthorizationError(
                "reviewer credential belongs to another inbox"
            )
        digest = sha256(credential.token.encode("ascii")).hexdigest()
        with self._grants_lock:
            grant = self._grants.get(digest)
            if (
                grant is None
                or grant.reviewer_id != credential.reviewer_id
                or credential.expires_at != grant.expires_at
            ):
                raise ProposalReviewerAuthorizationError(
                    "reviewer credential is invalid or revoked"
                )
            return digest, grant

    def _authorize_reviewer(self, credential: ProposalReviewerCredential) -> str:
        with self._grants_lock:
            digest, grant = self._find_grant(credential)
            now = self._now()
            if now >= grant.expires_at:
                self._grants.pop(digest, None)
                self._permission_gate.revoke(
                    grant.capability_id, authorized_by="host"
                )
                raise ProposalReviewerAuthorizationError(
                    "reviewer credential has expired"
                )
            decision = self._permission_gate._authorize_at(
                subject=grant.reviewer_id,
                action=_REVIEW_ACTION,
                resource=self._resource,
                at=now,
            )
            if not decision.allowed:
                raise ProposalReviewerAuthorizationError(
                    "review capability was denied"
                )
            return grant.reviewer_id

    def _prune_expired_grants(self) -> None:
        with self._grants_lock:
            now = self._now()
            for digest, grant in tuple(self._grants.items()):
                if now >= grant.expires_at:
                    self._grants.pop(digest, None)
                    self._permission_gate.revoke(
                        grant.capability_id, authorized_by="host"
                    )

    def _now(self) -> datetime:
        return _aware_utc(self._clock(), "host clock")

    async def _emit(self, event_type: str, payload: dict[str, object]) -> None:
        context = self._require_running()
        try:
            await context.event_bus.publish(
                Event.create(event_type, payload, producer=self.module_id)
            )
        except EventBusError as exc:
            # The inbox mutation has already committed; notifications are best-effort.
            context.logger.warning(
                "EFES proposal notification was not delivered",
                extra={"event_type": event_type, "error": type(exc).__name__},
            )
