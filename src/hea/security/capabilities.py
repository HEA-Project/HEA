"""Exact-scope capabilities with deny-by-default authorization."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from threading import RLock
from uuid import uuid4

from hea.security.audit import HashChainAuditLog


class CapabilityError(ValueError):
    """Raised when a capability is malformed or cannot be managed."""


@dataclass(frozen=True, slots=True)
class Capability:
    subject: str
    action: str
    resource: str
    expires_at: datetime | None = None
    capability_id: str = field(default_factory=lambda: str(uuid4()))
    issuer: str = "host"
    issued_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        for name in ("subject", "action", "resource", "issuer"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise CapabilityError(f"{name} must be a non-empty string")
            if "*" in value:
                raise CapabilityError("Wildcards are not supported; capability scopes must be exact")
        if self.issued_at.tzinfo is None:
            raise CapabilityError("issued_at must be timezone-aware")
        if self.expires_at is not None:
            if self.expires_at.tzinfo is None:
                raise CapabilityError("expires_at must be timezone-aware")
            if self.expires_at <= self.issued_at:
                raise CapabilityError("expires_at must be later than issued_at")

    @classmethod
    def for_duration(
        cls, subject: str, action: str, resource: str, *, ttl_seconds: float,
        issuer: str = "host",
    ) -> "Capability":
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, (int, float)) or ttl_seconds <= 0:
            raise CapabilityError("ttl_seconds must be a positive number")
        now = datetime.now(timezone.utc)
        return cls(
            subject=subject, action=action, resource=resource,
            issued_at=now, expires_at=now + timedelta(seconds=ttl_seconds), issuer=issuer,
        )

    def is_expired(self, now: datetime | None = None) -> bool:
        instant = now or datetime.now(timezone.utc)
        if instant.tzinfo is None:
            raise CapabilityError("authorization time must be timezone-aware")
        return self.expires_at is not None and instant >= self.expires_at


@dataclass(frozen=True, slots=True)
class PermissionDecision:
    allowed: bool
    reason: str
    capability_id: str | None = None


class PermissionGate:
    """Host-owned in-memory capability registry. No permission is implied."""

    def __init__(self, audit_log: HashChainAuditLog | None = None) -> None:
        self._capabilities: dict[str, Capability] = {}
        self._revoked: set[str] = set()
        self._lock = RLock()
        self._audit = audit_log

    def _audit_record(self, *, actor: str, action: str, decision: str, resource: str, reason: str) -> bool:
        if self._audit is None:
            return True
        try:
            self._audit.append(
                actor=actor, action=action, decision=decision,
                resource=resource, reason=reason,
            )
            return True
        except Exception:
            # Fail closed: an authorization decision is not allowed without its audit record.
            return False

    def grant(self, capability: Capability, *, authorized_by: str = "host") -> None:
        if not isinstance(capability, Capability):
            raise TypeError("grant expects a Capability")
        if authorized_by != "host":
            raise CapabilityError("Only the host authority may grant capabilities")
        with self._lock:
            if capability.capability_id in self._capabilities:
                raise CapabilityError("Capability ID already exists")
            if not self._audit_record(
                actor=authorized_by, action="capability.grant", decision="ALLOW",
                resource=capability.resource, reason=f"grant:{capability.capability_id}",
            ):
                raise CapabilityError("Audit unavailable; capability was not granted")
            self._capabilities[capability.capability_id] = capability

    def revoke(self, capability_id: str, *, authorized_by: str = "host") -> bool:
        if authorized_by != "host":
            raise CapabilityError("Only the host authority may revoke capabilities")
        with self._lock:
            capability = self._capabilities.get(capability_id)
            if capability is None:
                return False
            # Revocation is restrictive: apply it even if the audit backend fails.
            self._revoked.add(capability_id)
            if not self._audit_record(
                actor=authorized_by, action="capability.revoke", decision="ALLOW",
                resource=capability.resource, reason=f"revoke:{capability_id}",
            ):
                raise CapabilityError("Capability revoked, but its audit record could not be persisted")
            return True

    def authorize(
        self, *, subject: str, action: str, resource: str
    ) -> PermissionDecision:
        return self._authorize_at(
            subject=subject,
            action=action,
            resource=resource,
            at=datetime.now(timezone.utc),
        )

    def _authorize_at(
        self,
        *,
        subject: str,
        action: str,
        resource: str,
        at: datetime,
    ) -> PermissionDecision:
        """Internal Host clock hook; external callers always use current UTC time."""
        if not isinstance(at, datetime) or at.tzinfo is None or at.utcoffset() is None:
            raise CapabilityError("authorization time must be timezone-aware")
        now = at.astimezone(timezone.utc)
        with self._lock:
            matching = next((
                capability for capability in self._capabilities.values()
                if capability.capability_id not in self._revoked
                and capability.subject == subject
                and capability.action == action
                and capability.resource == resource
                and not capability.is_expired(now)
            ), None)

            if matching is None:
                audited = self._audit_record(
                    actor=subject, action=action, decision="DENY", resource=resource,
                    reason="no matching active capability",
                )
                reason = "no matching active capability" if audited else "audit unavailable; denied"
                return PermissionDecision(False, reason)

            if not self._audit_record(
                actor=subject, action=action, decision="ALLOW", resource=resource,
                reason=f"capability:{matching.capability_id}",
            ):
                return PermissionDecision(False, "audit unavailable; denied")
            return PermissionDecision(True, "matching active capability", matching.capability_id)

    def active_capabilities(self) -> tuple[Capability, ...]:
        now = datetime.now(timezone.utc)
        with self._lock:
            return tuple(
                cap for key, cap in self._capabilities.items()
                if key not in self._revoked and not cap.is_expired(now)
            )
