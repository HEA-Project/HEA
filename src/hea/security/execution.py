"""Host-owned, one-shot authorization boundary for registered actions.

This module never evaluates shell commands or dynamically loads handlers.
Applications register trusted Python callables before the Host starts.
"""
from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe
from threading import RLock
from types import MappingProxyType
from typing import Any
from uuid import uuid4

from .audit import AuditLogError, HashChainAuditLog
from .capabilities import Capability, PermissionGate

_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_SAFE_ACTION = re.compile(r"^[a-z][a-z0-9_.-]{0,95}$")
_MAX_PAYLOAD_BYTES = 16_384
_MAX_REQUEST_TTL_SECONDS = 600.0
_MAX_APPROVAL_TTL_SECONDS = 300.0
_MAX_PENDING_APPROVALS = 128
_MAX_LIFETIME_REQUESTS = 10_000
_EXECUTION_ACTION_PREFIX = "execution:"


class ExecutionBoundaryError(RuntimeError):
    """Base error for execution-boundary failures."""


class ExecutionDeniedError(ExecutionBoundaryError):
    """Raised when an execution request is not authorized."""


class ExecutionAuditError(ExecutionBoundaryError):
    """Raised when an execution decision cannot be safely audited."""


class ExecutionHandlerError(ExecutionBoundaryError):
    """Raised when a registered action handler fails."""


def _safe_id(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise ExecutionBoundaryError(f"{field_name} must be a safe identifier")
    return value


def _aware_utc(value: object, field_name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ExecutionBoundaryError(f"{field_name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _validate_action(value: object) -> str:
    if not isinstance(value, str) or not _SAFE_ACTION.fullmatch(value):
        raise ExecutionBoundaryError("action must be a valid exact action identifier")
    return value


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


def _validate_json_keys(value: Any) -> None:
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise ExecutionBoundaryError("payload object keys must be strings")
        for item in value.values():
            _validate_json_keys(item)
    elif isinstance(value, list):
        for item in value:
            _validate_json_keys(item)


@dataclass(frozen=True, slots=True)
class ExecutionRequest:
    """Immutable, expiring request. Payload is canonical JSON data, not code."""

    requester_id: str
    action: str
    resource: str
    payload: Mapping[str, Any]
    request_id: str = field(default_factory=lambda: str(uuid4()))
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    ttl_seconds: float = 120.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "requester_id", _safe_id(self.requester_id, "requester_id"))
        object.__setattr__(self, "request_id", _safe_id(self.request_id, "request_id"))
        object.__setattr__(self, "action", _validate_action(self.action))
        if (
            not isinstance(self.resource, str)
            or not self.resource
            or len(self.resource) > 512
            or "*" in self.resource
            or any(ord(char) < 32 or ord(char) == 127 for char in self.resource)
        ):
            raise ExecutionBoundaryError("resource must be a non-empty exact scope without wildcards")
        object.__setattr__(self, "created_at", _aware_utc(self.created_at, "created_at"))
        if (
            isinstance(self.ttl_seconds, bool)
            or not isinstance(self.ttl_seconds, (int, float))
            or not math.isfinite(self.ttl_seconds)
            or not 1 <= self.ttl_seconds <= _MAX_REQUEST_TTL_SECONDS
        ):
            raise ExecutionBoundaryError(
                f"ttl_seconds must be finite and within [1, {_MAX_REQUEST_TTL_SECONDS}]"
            )
        if not isinstance(self.payload, Mapping):
            raise ExecutionBoundaryError("payload must be a JSON object")
        try:
            _validate_json_keys(dict(self.payload))
            encoded = json.dumps(
                dict(self.payload),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            ).encode("utf-8")
            decoded = json.loads(encoded)
            _validate_json_keys(decoded)
        except (TypeError, ValueError, UnicodeError) as exc:
            raise ExecutionBoundaryError("payload must contain finite, JSON-serializable values") from exc
        if not isinstance(decoded, dict):
            raise ExecutionBoundaryError("payload must be a JSON object")
        if len(encoded) > _MAX_PAYLOAD_BYTES:
            raise ExecutionBoundaryError(
                f"payload exceeds the {_MAX_PAYLOAD_BYTES}-byte limit"
            )
        object.__setattr__(self, "payload", _freeze(decoded))

    @property
    def expires_at(self) -> datetime:
        return self.created_at + timedelta(seconds=float(self.ttl_seconds))

    @property
    def payload_sha256(self) -> str:
        encoded = json.dumps(
            _thaw(self.payload),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    @property
    def request_sha256(self) -> str:
        envelope = {
            "request_id": self.request_id,
            "requester_id": self.requester_id,
            "action": self.action,
            "resource": self.resource,
            "payload_sha256": self.payload_sha256,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
        }
        encoded = json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class ExecutionApprovalCredential:
    """Short-lived bearer token tied to one request and one approver."""

    request_id: str
    request_sha256: str
    approver_id: str
    expires_at: datetime
    token: str = field(repr=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "request_id", _safe_id(self.request_id, "request_id"))
        object.__setattr__(self, "approver_id", _safe_id(self.approver_id, "approver_id"))
        if not isinstance(self.request_sha256, str) or not re.fullmatch(
            r"[0-9a-f]{64}", self.request_sha256
        ):
            raise ExecutionBoundaryError("request_sha256 must be a SHA-256 digest")
        object.__setattr__(self, "expires_at", _aware_utc(self.expires_at, "expires_at"))
        if (
            not isinstance(self.token, str)
            or not 40 <= len(self.token) <= 128
            or not self.token.isascii()
            or not all(char.isalnum() or char in "-_" for char in self.token)
        ):
            raise ExecutionBoundaryError("approval token has an invalid format")


@dataclass(frozen=True, slots=True)
class _ApprovalGrant:
    request_id: str
    request_sha256: str
    approver_id: str
    capability_id: str
    expires_at: datetime


class ExecutionBoundary:
    """Allowlisted action dispatcher with explicit approval and one-shot grants.

    human_confirmed=True is an assertion by the trusted application layer.
    This class does not authenticate people or display a confirmation prompt.
    The application must authenticate the approver and collect confirmation
    for the exact request before calling approve().
    """

    def __init__(
        self,
        permission_gate: PermissionGate,
        *,
        audit_log: HashChainAuditLog | None,
    ) -> None:
        if not isinstance(permission_gate, PermissionGate):
            raise TypeError("permission_gate must be a PermissionGate")
        if audit_log is not None and not isinstance(audit_log, HashChainAuditLog):
            raise TypeError("audit_log must be a HashChainAuditLog or None")
        self._permission_gate = permission_gate
        self._audit_log = audit_log
        self._handlers: dict[str, Callable[[Mapping[str, Any]], Any]] = {}
        self._pending: dict[str, _ApprovalGrant] = {}
        self._issued_request_ids: set[str] = set()
        self._sealed = False
        self._closed = False
        self._lock = RLock()
        self._dispatch_lock = asyncio.Lock()

    def register_handler(
        self,
        action: str,
        handler: Callable[[Mapping[str, Any]], Any],
    ) -> None:
        """Register trusted, fixed application code before Host startup."""
        safe_action = _validate_action(action)
        if not callable(handler):
            raise TypeError("handler must be callable")
        with self._lock:
            if self._sealed or self._closed:
                raise ExecutionBoundaryError("execution handler registry is sealed")
            if safe_action in self._handlers:
                raise ExecutionBoundaryError("an execution handler is already registered for this action")
            self._handlers[safe_action] = handler

    def seal(self) -> None:
        with self._lock:
            if self._closed:
                raise ExecutionBoundaryError("execution boundary is closed")
            self._sealed = True

    def health(self) -> dict[str, object]:
        with self._lock:
            return {
                "sealed": self._sealed,
                "closed": self._closed,
                "registered_actions": tuple(sorted(self._handlers)),
                "pending_approvals": len(self._pending),
                "audit_available": self._audit_log is not None,
            }

    def approve(
        self,
        request: ExecutionRequest,
        *,
        approver_id: str,
        human_confirmed: bool,
        ttl_seconds: float = 60.0,
    ) -> ExecutionApprovalCredential:
        """Issue a one-shot grant after an authenticated human confirmation."""
        if not isinstance(request, ExecutionRequest):
            raise TypeError("request must be an ExecutionRequest")
        safe_approver = _safe_id(approver_id, "approver_id")
        if human_confirmed is not True:
            raise ExecutionDeniedError("explicit human confirmation is required")
        if (
            isinstance(ttl_seconds, bool)
            or not isinstance(ttl_seconds, (int, float))
            or not math.isfinite(ttl_seconds)
            or not 1 <= ttl_seconds <= _MAX_APPROVAL_TTL_SECONDS
        ):
            raise ExecutionBoundaryError(
                f"approval ttl_seconds must be finite and within [1, {_MAX_APPROVAL_TTL_SECONDS}]"
            )
        if self._audit_log is None:
            raise ExecutionAuditError("execution approvals require a configured hash-chain audit log")

        now = datetime.now(timezone.utc)
        with self._lock:
            if not self._sealed or self._closed:
                raise ExecutionDeniedError("execution boundary is not active")
            if request.action not in self._handlers:
                raise ExecutionDeniedError("requested action is not registered")
            if request.expires_at <= now:
                raise ExecutionDeniedError("execution request has expired")
            if request.created_at > now + timedelta(seconds=5):
                raise ExecutionDeniedError("execution request timestamp is in the future")
            self._prune_expired_locked(now)
            if request.request_id in self._issued_request_ids:
                raise ExecutionDeniedError("request_id has already been approved or consumed")
            if len(self._pending) >= _MAX_PENDING_APPROVALS:
                raise ExecutionDeniedError("pending approval capacity would be exceeded")
            if len(self._issued_request_ids) >= _MAX_LIFETIME_REQUESTS:
                raise ExecutionDeniedError("execution request lifetime capacity has been reached")

            expires_at = min(
                request.expires_at,
                now + timedelta(seconds=float(ttl_seconds)),
            )
            if expires_at <= now:
                raise ExecutionDeniedError("execution approval would already be expired")

            capability = Capability(
                subject=safe_approver,
                action=f"{_EXECUTION_ACTION_PREFIX}{request.action}",
                resource=request.resource,
                issued_at=now,
                expires_at=expires_at,
                issuer="host",
            )
            token = token_urlsafe(32)
            digest = hashlib.sha256(token.encode("ascii")).hexdigest()
            self._permission_gate.grant(capability, authorized_by="host")
            try:
                self._audit(
                    actor=safe_approver,
                    action="execution.approval",
                    decision="ALLOW",
                    resource=request.resource,
                    reason=f"request:{request.request_id};request_sha256:{request.request_sha256}",
                )
            except Exception:
                # The audit chain is mandatory. Do not leave a usable grant
                # when the explicit approval record cannot be committed.
                try:
                    self._permission_gate.revoke(
                        capability.capability_id,
                        authorized_by="host",
                    )
                except Exception:
                    pass
                raise
            self._pending[digest] = _ApprovalGrant(
                request_id=request.request_id,
                request_sha256=request.request_sha256,
                approver_id=safe_approver,
                capability_id=capability.capability_id,
                expires_at=expires_at,
            )
            self._issued_request_ids.add(request.request_id)
            return ExecutionApprovalCredential(
                request_id=request.request_id,
                request_sha256=request.request_sha256,
                approver_id=safe_approver,
                expires_at=expires_at,
                token=token,
            )

    def revoke(self, credential: ExecutionApprovalCredential) -> bool:
        if not isinstance(credential, ExecutionApprovalCredential):
            raise TypeError("credential must be an ExecutionApprovalCredential")
        digest = hashlib.sha256(credential.token.encode("ascii")).hexdigest()
        with self._lock:
            grant = self._pending.pop(digest, None)
            if grant is None:
                return False
            try:
                return self._permission_gate.revoke(
                    grant.capability_id,
                    authorized_by="host",
                )
            finally:
                # Removing the bearer token is restrictive even when audit IO fails.
                self._pending.pop(digest, None)

    async def execute(
        self,
        request: ExecutionRequest,
        credential: ExecutionApprovalCredential,
    ) -> Any:
        """Serialize dispatch and wait for the current handler before shutdown."""
        async with self._dispatch_lock:
            return await self._execute_serialized(request, credential)

    async def _execute_serialized(
        self,
        request: ExecutionRequest,
        credential: ExecutionApprovalCredential,
    ) -> Any:
        """Consume one exact approval and dispatch its registered handler once."""
        if not isinstance(request, ExecutionRequest):
            raise TypeError("request must be an ExecutionRequest")
        if not isinstance(credential, ExecutionApprovalCredential):
            raise ExecutionDeniedError("a valid execution approval is required")

        token_digest = hashlib.sha256(credential.token.encode("ascii")).hexdigest()
        with self._lock:
            if self._closed or not self._sealed:
                raise ExecutionDeniedError("execution boundary is not active")
            grant = self._pending.get(token_digest)
            if grant is None:
                raise ExecutionDeniedError("approval is invalid, revoked or already consumed")
            now = datetime.now(timezone.utc)
            if (
                grant.request_id != request.request_id
                or grant.request_sha256 != request.request_sha256
                or credential.request_id != request.request_id
                or credential.request_sha256 != request.request_sha256
                or grant.approver_id != credential.approver_id
                or grant.expires_at != credential.expires_at
            ):
                raise ExecutionDeniedError("approval does not match this exact request")
            if now >= grant.expires_at or now >= request.expires_at:
                self._pending.pop(token_digest, None)
                self._permission_gate.revoke(grant.capability_id, authorized_by="host")
                raise ExecutionDeniedError("execution approval or request has expired")
            handler = self._handlers.get(request.action)
            if handler is None:
                raise ExecutionDeniedError("requested action is no longer registered")

            decision = self._permission_gate.authorize(
                subject=grant.approver_id,
                action=f"{_EXECUTION_ACTION_PREFIX}{request.action}",
                resource=request.resource,
            )
            if not decision.allowed:
                self._pending.pop(token_digest, None)
                try:
                    self._permission_gate.revoke(
                        grant.capability_id,
                        authorized_by="host",
                    )
                except Exception as exc:
                    raise ExecutionAuditError(
                        "denied approval was consumed but capability cleanup could not be audited"
                    ) from exc
                raise ExecutionDeniedError("execution capability was denied")

            # Consume before dispatch: cancellation or handler failure never
            # makes this approval replayable.
            self._pending.pop(token_digest, None)
            try:
                self._permission_gate.revoke(grant.capability_id, authorized_by="host")
            except Exception as exc:
                raise ExecutionAuditError(
                    "approval was consumed but capability revocation could not be audited"
                ) from exc
            self._audit(
                actor=grant.approver_id,
                action="execution.dispatch",
                decision="ALLOW",
                resource=request.resource,
                reason=f"request:{request.request_id};request_sha256:{request.request_sha256}",
            )

        try:
            result = handler(request.payload)
            if inspect.isawaitable(result):
                result = await result
        except asyncio.CancelledError:
            self._audit(
                actor=grant.approver_id,
                action="execution.cancelled",
                decision="DENY",
                resource=request.resource,
                reason=f"request:{request.request_id};request_sha256:{request.request_sha256}",
            )
            raise
        except Exception as exc:
            try:
                self._audit(
                    actor=grant.approver_id,
                    action="execution.failed",
                    decision="DENY",
                    resource=request.resource,
                    reason=f"request:{request.request_id};error:{type(exc).__name__}",
                )
            except ExecutionAuditError:
                raise
            raise ExecutionHandlerError(
                f"registered action handler failed ({type(exc).__name__})"
            ) from exc

        self._audit(
            actor=grant.approver_id,
            action="execution.completed",
            decision="ALLOW",
            resource=request.resource,
            reason=f"request:{request.request_id};request_sha256:{request.request_sha256}",
        )
        return result

    async def close(self) -> None:
        """Reject new dispatches, wait for an active handler, then revoke grants."""
        async with self._dispatch_lock:
            errors: list[Exception] = []
            with self._lock:
                self._closed = True
                for digest, grant in tuple(self._pending.items()):
                    self._pending.pop(digest, None)
                    try:
                        self._permission_gate.revoke(
                            grant.capability_id,
                            authorized_by="host",
                        )
                    except Exception as exc:
                        errors.append(exc)
            if errors:
                raise ExecutionAuditError(
                    f"could not audit revocation of {len(errors)} pending approval(s)"
                ) from errors[0]

    def _prune_expired_locked(self, now: datetime) -> None:
        """Remove expired bearer grants and revoke their PermissionGate entries."""
        errors: list[Exception] = []
        for digest, grant in tuple(self._pending.items()):
            if now < grant.expires_at:
                continue
            self._pending.pop(digest, None)
            try:
                self._permission_gate.revoke(
                    grant.capability_id,
                    authorized_by="host",
                )
            except Exception as exc:
                errors.append(exc)
        if errors:
            raise ExecutionAuditError(
                f"could not audit cleanup of {len(errors)} expired approval(s)"
            ) from errors[0]

    def _audit(self, *, actor: str, action: str, decision: str, resource: str, reason: str) -> None:
        if self._audit_log is None:
            raise ExecutionAuditError("execution requires a configured hash-chain audit log")
        try:
            self._audit_log.append(
                actor=actor,
                action=action,
                decision=decision,
                resource=resource,
                reason=reason,
            )
        except (AuditLogError, OSError, ValueError) as exc:
            raise ExecutionAuditError("execution audit log is unavailable; request denied") from exc
