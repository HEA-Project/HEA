"""Versioned, non-personal SentimentDisposition contracts and engine/store.

All target references are opaque identifiers registered by the application as
non-personal objects. Evidence is structured metadata only; this module never
ingests conversation text, profiles people, or infers attachment.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from enum import Enum
from hashlib import sha256
import json
import math
import re
from threading import RLock
from types import MappingProxyType
from typing import Any

from .contracts import EvidenceStatus


SENTIMENT_SCHEMA_VERSION = 1
SENTIMENT_ENGINE_ID = "efes.sentiment_engine"
SENTIMENT_ALGORITHM_VERSION = "efes-sentiment-v1"
SENTIMENT_STORE_ID = "efes.sentiment_store"
MAX_SENTIMENT_TARGETS = 256
MAX_SENTIMENT_EVIDENCE = 64
MAX_SENTIMENT_REVISIONS_PER_TARGET = 128
MAX_SENTIMENT_DISPOSITIONS = 1_024
MAX_SENTIMENT_PROVENANCE = 128
MAX_SENTIMENT_SNAPSHOT_BYTES = 1_000_000

_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_PERSONAL_NAMESPACE_PREFIXES = frozenset(
    {"person", "people", "human", "user", "users", "account", "identity",
     "relationship", "contact", "customer", "patient", "employee"}
)


class SentimentDispositionError(ValueError):
    """Base error for I4 target, evidence, policy and disposition contracts."""


class SentimentTargetError(SentimentDispositionError):
    """Raised when a target is not an explicitly registered non-personal object."""


class SentimentPolicyError(SentimentDispositionError):
    """Raised when a disposition policy is invalid or incompatible."""


class SentimentEvidenceError(SentimentDispositionError):
    """Raised when evidence contains invalid, mismatched or unsafe input."""


class SentimentStoreError(RuntimeError):
    """Base error for bounded disposition store operations."""


class SentimentStoreConflictError(SentimentStoreError):
    """Raised when an update was computed from a stale revision."""


class SentimentStoreCapacityError(SentimentStoreError):
    """Raised when an explicit store capacity would be exceeded."""


class SentimentStorePersistenceError(SentimentStoreError):
    """Raised when optional encrypted persistence fails."""


class SentimentTargetKind(str, Enum):
    CONCEPT = "concept"
    PROJECT = "project"
    TASK = "task"
    SOFTWARE_COMPONENT = "software_component"
    ARTIFACT = "artifact"
    TECHNICAL_RESOURCE = "technical_resource"


class SentimentStance(str, Enum):
    POSITIVE = "positive"
    NEGATIVE = "negative"
    AMBIVALENT = "ambivalent"
    UNRESOLVED = "unresolved"


class SentimentDirection(str, Enum):
    SUPPORTS = "supports"
    OPPOSES = "opposes"


class ContradictionMode(str, Enum):
    PRESERVE_AMBIVALENCE = "preserve_ambivalence"
    DOMINANT_DIRECTION = "dominant_direction"
    UNRESOLVED = "unresolved"


class SentimentDispositionStatus(str, Enum):
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    EXPIRED = "expired"
    RETRACTED = "retracted"


def _identifier(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise SentimentDispositionError(f"{field_name} must be a safe identifier")
    return value


def _text(value: object, field_name: str, maximum: int = 128) -> str:
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or len(value) > maximum
    ):
        raise SentimentDispositionError(
            f"{field_name} must be non-empty bounded text without outer whitespace"
        )
    return value


def _aware_utc(value: object, field_name: str) -> datetime:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        raise SentimentDispositionError(
            f"{field_name} must be a timezone-aware datetime"
        )
    return value.astimezone(timezone.utc)


def _finite(value: object, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SentimentDispositionError(f"{field_name} must be a finite number")
    try:
        numeric = float(value)
    except (OverflowError, ValueError) as exc:
        raise SentimentDispositionError(
            f"{field_name} must be a finite number"
        ) from exc
    if not math.isfinite(numeric):
        raise SentimentDispositionError(f"{field_name} must be finite")
    return numeric


def _refs(values: object, field_name: str, *, allow_empty: bool = True) -> tuple[str, ...]:
    if not isinstance(values, (tuple, list)):
        raise SentimentDispositionError(f"{field_name} must be a tuple or list")
    result = tuple(_identifier(value, field_name) for value in values)
    if len(result) != len(set(result)):
        raise SentimentDispositionError(f"{field_name} cannot contain duplicates")
    if not allow_empty and not result:
        raise SentimentDispositionError(f"{field_name} cannot be empty")
    if len(result) > MAX_SENTIMENT_PROVENANCE:
        raise SentimentDispositionError(
            f"{field_name} exceeds {MAX_SENTIMENT_PROVENANCE} references"
        )
    return result


def _plain_json(value: Any, *, depth: int = 0) -> Any:
    if depth > 8:
        raise SentimentDispositionError("JSON value exceeds maximum nesting depth")
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise SentimentDispositionError("JSON values must be finite")
        return value
    if isinstance(value, Mapping):
        plain: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise SentimentDispositionError("JSON object keys must be strings")
            plain[key] = _plain_json(item, depth=depth + 1)
        return plain
    if isinstance(value, (tuple, list)):
        return [_plain_json(item, depth=depth + 1) for item in value]
    raise SentimentDispositionError(
        f"unsupported JSON value type: {type(value).__name__}"
    )


def _freeze_json(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType(
            {key: _freeze_json(item) for key, item in value.items()}
        )
    if isinstance(value, list):
        return tuple(_freeze_json(item) for item in value)
    return value


def _thaw_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_json(item) for item in value]
    return value


@dataclass(frozen=True, slots=True)
class NonPersonalTarget:
    """Opaque target reference explicitly registered as a non-personal object."""

    target_ref: str
    target_kind: SentimentTargetKind
    registered_by: str
    registered_at: datetime
    schema_version: int = SENTIMENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        try:
            target_ref = _identifier(self.target_ref, "target_ref")
        except SentimentDispositionError as exc:
            raise SentimentTargetError("target_ref must be a safe opaque identifier") from exc
        object.__setattr__(self, "target_ref", target_ref)
        if not isinstance(self.target_kind, SentimentTargetKind):
            raise SentimentTargetError("target_kind must be an allowed non-personal kind")
        object.__setattr__(
            self, "registered_by", _identifier(self.registered_by, "registered_by")
        )
        object.__setattr__(
            self, "registered_at", _aware_utc(self.registered_at, "registered_at")
        )
        if (
            isinstance(self.schema_version, bool)
            or self.schema_version != SENTIMENT_SCHEMA_VERSION
        ):
            raise SentimentTargetError("unsupported target schema_version")
        namespaces = {
            part.casefold() for part in re.split(r"[:/.]", self.target_ref)
        }
        if namespaces & _PERSONAL_NAMESPACE_PREFIXES:
            raise SentimentTargetError(
                "personal, account and relationship namespaces are not permitted"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_ref": self.target_ref,
            "target_kind": self.target_kind.value,
            "registered_by": self.registered_by,
            "registered_at": self.registered_at.isoformat(),
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "NonPersonalTarget":
        expected = {
            "target_ref", "target_kind", "registered_by",
            "registered_at", "schema_version",
        }
        if not isinstance(payload, Mapping) or set(payload) != expected:
            raise SentimentTargetError("NonPersonalTarget fields are invalid")
        try:
            return cls(
                target_ref=payload["target_ref"],
                target_kind=SentimentTargetKind(payload["target_kind"]),
                registered_by=payload["registered_by"],
                registered_at=datetime.fromisoformat(payload["registered_at"]),
                schema_version=payload["schema_version"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, SentimentDispositionError):
                raise
            raise SentimentTargetError("invalid serialized NonPersonalTarget") from exc


class NonPersonalTargetRegistry:
    """Explicit application-controlled registry of permitted object targets."""

    def __init__(self, *, max_targets: int = MAX_SENTIMENT_TARGETS) -> None:
        if (
            isinstance(max_targets, bool)
            or not isinstance(max_targets, int)
            or not 1 <= max_targets <= MAX_SENTIMENT_TARGETS
        ):
            raise SentimentTargetError(
                f"max_targets must be between 1 and {MAX_SENTIMENT_TARGETS}"
            )
        self._max_targets = max_targets
        self._targets: dict[str, NonPersonalTarget] = {}
        self._lock = RLock()

    def register(
        self,
        target_ref: str,
        target_kind: SentimentTargetKind,
        *,
        registered_by: str,
        registered_at: datetime,
    ) -> NonPersonalTarget:
        target = NonPersonalTarget(
            target_ref=target_ref,
            target_kind=target_kind,
            registered_by=registered_by,
            registered_at=registered_at,
        )
        with self._lock:
            existing = self._targets.get(target.target_ref)
            if existing is not None:
                if existing != target:
                    raise SentimentTargetError(
                        "a registered target reference cannot change kind or registration metadata"
                    )
                return existing
            if len(self._targets) >= self._max_targets:
                raise SentimentTargetError("non-personal target registry is full")
            self._targets[target.target_ref] = target
            return target

    def resolve(self, target_ref: str) -> NonPersonalTarget | None:
        reference = _identifier(target_ref, "target_ref")
        with self._lock:
            return self._targets.get(reference)

    @property
    def targets(self) -> tuple[NonPersonalTarget, ...]:
        with self._lock:
            return tuple(
                self._targets[key] for key in sorted(self._targets)
            )

    def require(self, target: NonPersonalTarget) -> NonPersonalTarget:
        if not isinstance(target, NonPersonalTarget):
            raise SentimentTargetError(
                "target must be a registered NonPersonalTarget, not a free-form reference"
            )
        with self._lock:
            registered = self._targets.get(target.target_ref)
        if registered is not target:
            raise SentimentTargetError(
                "target is not registered in this NonPersonalTargetRegistry"
            )
        return registered


@dataclass(frozen=True, slots=True)
class SentimentEvidence:
    """Structured, reference-only evidence; it contains no text or raw payload."""

    evidence_id: str
    target_ref: str
    event_ref: str
    direction: SentimentDirection
    strength: float
    status: EvidenceStatus
    observed_at: datetime
    provenance: tuple[str, ...]
    importance: float | None = None
    schema_version: int = SENTIMENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for name in ("evidence_id", "target_ref", "event_ref"):
            try:
                value = _identifier(getattr(self, name), name)
            except SentimentDispositionError as exc:
                raise SentimentEvidenceError(
                    f"{name} must be a safe opaque identifier"
                ) from exc
            object.__setattr__(self, name, value)
        namespaces = {
            part.casefold() for part in re.split(r"[:/.]", self.target_ref)
        }
        if namespaces & _PERSONAL_NAMESPACE_PREFIXES:
            raise SentimentEvidenceError(
                "evidence cannot target a personal, account or relationship namespace"
            )
        if not isinstance(self.direction, SentimentDirection):
            raise SentimentEvidenceError("direction must be SentimentDirection")
        if not isinstance(self.status, EvidenceStatus) or self.status is EvidenceStatus.UNKNOWN:
            raise SentimentEvidenceError(
                "evidence status must be OBSERVED, DERIVED or INFERRED"
            )
        try:
            strength = _finite(self.strength, "strength")
        except SentimentDispositionError as exc:
            raise SentimentEvidenceError("strength must be a finite number") from exc
        if not 0.0 <= strength <= 1.0:
            raise SentimentEvidenceError("strength must be within [0, 1]")
        object.__setattr__(self, "strength", strength)
        if self.importance is not None:
            try:
                importance = _finite(self.importance, "importance")
            except SentimentDispositionError as exc:
                raise SentimentEvidenceError(
                    "importance must be a finite number"
                ) from exc
            if not 0.0 <= importance <= 1.0:
                raise SentimentEvidenceError("importance must be within [0, 1]")
            object.__setattr__(self, "importance", importance)
        object.__setattr__(
            self, "observed_at", _aware_utc(self.observed_at, "observed_at")
        )
        try:
            provenance = _refs(
                self.provenance, "provenance", allow_empty=False
            )
        except SentimentDispositionError as exc:
            raise SentimentEvidenceError("evidence provenance is invalid") from exc
        object.__setattr__(self, "provenance", provenance)
        if self.event_ref not in self.provenance:
            raise SentimentEvidenceError(
                "provenance must include the supporting event reference"
            )
        if (
            isinstance(self.schema_version, bool)
            or self.schema_version != SENTIMENT_SCHEMA_VERSION
        ):
            raise SentimentEvidenceError("unsupported evidence schema_version")

    def to_dict(self) -> dict[str, Any]:
        return {
            "evidence_id": self.evidence_id,
            "target_ref": self.target_ref,
            "event_ref": self.event_ref,
            "direction": self.direction.value,
            "strength": self.strength,
            "status": self.status.value,
            "observed_at": self.observed_at.isoformat(),
            "provenance": list(self.provenance),
            "importance": self.importance,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "SentimentEvidence":
        expected = {
            "evidence_id", "target_ref", "event_ref", "direction", "strength",
            "status", "observed_at", "provenance", "importance", "schema_version",
        }
        if not isinstance(payload, Mapping) or set(payload) != expected:
            raise SentimentEvidenceError("SentimentEvidence fields are invalid")
        try:
            return cls(
                evidence_id=payload["evidence_id"],
                target_ref=payload["target_ref"],
                event_ref=payload["event_ref"],
                direction=SentimentDirection(payload["direction"]),
                strength=payload["strength"],
                status=EvidenceStatus(payload["status"]),
                observed_at=datetime.fromisoformat(payload["observed_at"]),
                provenance=tuple(payload["provenance"]),
                importance=payload["importance"],
                schema_version=payload["schema_version"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, SentimentDispositionError):
                raise
            raise SentimentEvidenceError("invalid serialized SentimentEvidence") from exc


@dataclass(frozen=True, slots=True)
class SentimentEvaluationPolicy:
    """Explicit policy for evidence windows, contradiction and optional metrics."""

    policy_id: str
    version: str
    evidence_window_seconds: float
    validity_seconds: float
    allowed_statuses: tuple[EvidenceStatus, ...]
    minimum_evidence_count: int = 1
    maximum_evidence_count: int = MAX_SENTIMENT_EVIDENCE
    contradiction_mode: ContradictionMode = ContradictionMode.PRESERVE_AMBIVALENCE
    dominance_threshold: float = 0.25
    emit_valence: bool = False
    emit_importance: bool = False
    schema_version: int = SENTIMENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "policy_id", _identifier(self.policy_id, "policy_id"))
        object.__setattr__(self, "version", _identifier(self.version, "version"))
        for name in ("evidence_window_seconds", "validity_seconds"):
            try:
                value = _finite(getattr(self, name), name)
            except SentimentDispositionError as exc:
                raise SentimentPolicyError(f"{name} must be a finite number") from exc
            if not 60.0 <= value <= 31_536_000.0:
                raise SentimentPolicyError(
                    f"{name} must be between 60 and 31,536,000 seconds"
                )
            object.__setattr__(self, name, value)
        statuses = self.allowed_statuses
        if not isinstance(statuses, (tuple, list)) or not statuses:
            raise SentimentPolicyError("allowed_statuses must be a non-empty sequence")
        if any(
            not isinstance(item, EvidenceStatus) or item is EvidenceStatus.UNKNOWN
            for item in statuses
        ):
            raise SentimentPolicyError(
                "allowed_statuses may contain only OBSERVED, DERIVED or INFERRED"
            )
        if len(statuses) != len(set(statuses)):
            raise SentimentPolicyError("allowed_statuses cannot contain duplicates")
        object.__setattr__(
            self, "allowed_statuses", tuple(sorted(statuses, key=lambda item: item.value))
        )
        for name in ("minimum_evidence_count", "maximum_evidence_count"):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 1 <= value <= MAX_SENTIMENT_EVIDENCE
            ):
                raise SentimentPolicyError(
                    f"{name} must be between 1 and {MAX_SENTIMENT_EVIDENCE}"
                )
        if self.minimum_evidence_count > self.maximum_evidence_count:
            raise SentimentPolicyError(
                "minimum_evidence_count cannot exceed maximum_evidence_count"
            )
        if not isinstance(self.contradiction_mode, ContradictionMode):
            raise SentimentPolicyError("contradiction_mode is invalid")
        threshold = _finite(self.dominance_threshold, "dominance_threshold")
        if not 0.0 < threshold <= 1.0:
            raise SentimentPolicyError("dominance_threshold must be in (0, 1]")
        object.__setattr__(self, "dominance_threshold", threshold)
        if not isinstance(self.emit_valence, bool) or not isinstance(self.emit_importance, bool):
            raise SentimentPolicyError("emit_valence and emit_importance must be booleans")
        if (
            isinstance(self.schema_version, bool)
            or self.schema_version != SENTIMENT_SCHEMA_VERSION
        ):
            raise SentimentPolicyError("unsupported policy schema_version")

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "version": self.version,
            "evidence_window_seconds": self.evidence_window_seconds,
            "validity_seconds": self.validity_seconds,
            "allowed_statuses": [item.value for item in self.allowed_statuses],
            "minimum_evidence_count": self.minimum_evidence_count,
            "maximum_evidence_count": self.maximum_evidence_count,
            "contradiction_mode": self.contradiction_mode.value,
            "dominance_threshold": self.dominance_threshold,
            "emit_valence": self.emit_valence,
            "emit_importance": self.emit_importance,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "SentimentEvaluationPolicy":
        expected = {
            "policy_id", "version", "evidence_window_seconds", "validity_seconds",
            "allowed_statuses", "minimum_evidence_count", "maximum_evidence_count",
            "contradiction_mode", "dominance_threshold", "emit_valence",
            "emit_importance", "schema_version",
        }
        if not isinstance(payload, Mapping) or set(payload) != expected:
            raise SentimentPolicyError("SentimentEvaluationPolicy fields are invalid")
        try:
            return cls(
                policy_id=payload["policy_id"],
                version=payload["version"],
                evidence_window_seconds=payload["evidence_window_seconds"],
                validity_seconds=payload["validity_seconds"],
                allowed_statuses=tuple(EvidenceStatus(item) for item in payload["allowed_statuses"]),
                minimum_evidence_count=payload["minimum_evidence_count"],
                maximum_evidence_count=payload["maximum_evidence_count"],
                contradiction_mode=ContradictionMode(payload["contradiction_mode"]),
                dominance_threshold=payload["dominance_threshold"],
                emit_valence=payload["emit_valence"],
                emit_importance=payload["emit_importance"],
                schema_version=payload["schema_version"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, SentimentDispositionError):
                raise
            raise SentimentPolicyError("invalid serialized policy") from exc


@dataclass(frozen=True, slots=True)
class SentimentDisposition:
    """Immutable revision of a software disposition toward a registered object."""

    disposition_id: str
    target_ref: str
    target_kind: SentimentTargetKind
    policy_id: str
    policy_version: str
    stance: SentimentStance
    valence: float | None
    importance: float | None
    evidence_status: EvidenceStatus
    confidence: float | None
    provenance: tuple[str, ...]
    supporting_event_refs: tuple[str, ...]
    created_at: datetime
    updated_at: datetime
    valid_until: datetime
    revision: int
    algorithm_version: str = SENTIMENT_ALGORITHM_VERSION
    schema_version: int = SENTIMENT_SCHEMA_VERSION
    status: SentimentDispositionStatus = SentimentDispositionStatus.ACTIVE
    reason_code: str | None = None

    def __post_init__(self) -> None:
        for name in (
            "disposition_id", "target_ref", "policy_id", "policy_version",
            "algorithm_version",
        ):
            object.__setattr__(self, name, _identifier(getattr(self, name), name))
        if not isinstance(self.target_kind, SentimentTargetKind):
            raise SentimentDispositionError("target_kind is invalid")
        namespaces = {
            part.casefold() for part in re.split(r"[:/.]", self.target_ref)
        }
        if namespaces & _PERSONAL_NAMESPACE_PREFIXES:
            raise SentimentTargetError(
                "personal, account and relationship targets are not permitted"
            )
        if self.disposition_id != _stable_disposition_id(
            self.target_ref, self.policy_id, self.policy_version
        ):
            raise SentimentDispositionError(
                "disposition_id does not match its target and policy identity"
            )
        if not isinstance(self.stance, SentimentStance):
            raise SentimentDispositionError("stance is invalid")
        if not isinstance(self.status, SentimentDispositionStatus):
            raise SentimentDispositionError("status is invalid")
        if not isinstance(self.evidence_status, EvidenceStatus):
            raise SentimentDispositionError("evidence_status is invalid")
        if self.valence is not None:
            valence = _finite(self.valence, "valence")
            if not -1.0 <= valence <= 1.0:
                raise SentimentDispositionError("valence must be within [-1, 1]")
            object.__setattr__(self, "valence", valence)
        if self.importance is not None:
            importance = _finite(self.importance, "importance")
            if not 0.0 <= importance <= 1.0:
                raise SentimentDispositionError("importance must be within [0, 1]")
            object.__setattr__(self, "importance", importance)
        if self.confidence is not None:
            confidence = _finite(self.confidence, "confidence")
            if not 0.0 <= confidence <= 1.0:
                raise SentimentDispositionError("confidence must be within [0, 1]")
            object.__setattr__(self, "confidence", confidence)
        if self.evidence_status is EvidenceStatus.UNKNOWN:
            if self.stance is not SentimentStance.UNRESOLVED:
                raise SentimentDispositionError(
                    "UNKNOWN evidence requires UNRESOLVED stance"
                )
            if self.confidence is not None:
                raise SentimentDispositionError(
                    "UNKNOWN dispositions cannot carry confidence"
                )
        provenance = _refs(self.provenance, "provenance")
        support = _refs(self.supporting_event_refs, "supporting_event_refs")
        if self.evidence_status is EvidenceStatus.UNKNOWN and support:
            raise SentimentDispositionError(
                "UNKNOWN dispositions cannot claim supporting event references"
            )
        if self.evidence_status is not EvidenceStatus.UNKNOWN and not support:
            raise SentimentDispositionError(
                "known dispositions require at least one supporting event"
            )
        object.__setattr__(self, "provenance", provenance)
        object.__setattr__(self, "supporting_event_refs", support)
        created = _aware_utc(self.created_at, "created_at")
        updated = _aware_utc(self.updated_at, "updated_at")
        valid_until = _aware_utc(self.valid_until, "valid_until")
        if updated < created or valid_until <= created:
            raise SentimentDispositionError(
                "timestamps must satisfy created_at <= updated_at and valid_until > created_at"
            )
        if (
            self.status is SentimentDispositionStatus.ACTIVE
            and valid_until <= updated
        ):
            raise SentimentDispositionError(
                "ACTIVE dispositions must be updated before valid_until"
            )
        object.__setattr__(self, "created_at", created)
        object.__setattr__(self, "updated_at", updated)
        object.__setattr__(self, "valid_until", valid_until)
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            raise SentimentDispositionError("revision must be a positive integer")
        if (
            isinstance(self.schema_version, bool)
            or self.schema_version != SENTIMENT_SCHEMA_VERSION
        ):
            raise SentimentDispositionError("unsupported disposition schema_version")
        if self.reason_code is not None:
            object.__setattr__(
                self, "reason_code", _identifier(self.reason_code, "reason_code")
            )
        if self.status in (
            SentimentDispositionStatus.EXPIRED,
            SentimentDispositionStatus.RETRACTED,
        ) and self.reason_code is None:
            raise SentimentDispositionError(
                "EXPIRED and RETRACTED dispositions require a reason_code"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "disposition_id": self.disposition_id,
            "target_ref": self.target_ref,
            "target_kind": self.target_kind.value,
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "stance": self.stance.value,
            "valence": self.valence,
            "importance": self.importance,
            "evidence_status": self.evidence_status.value,
            "confidence": self.confidence,
            "provenance": list(self.provenance),
            "supporting_event_refs": list(self.supporting_event_refs),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "valid_until": self.valid_until.isoformat(),
            "revision": self.revision,
            "algorithm_version": self.algorithm_version,
            "schema_version": self.schema_version,
            "status": self.status.value,
            "reason_code": self.reason_code,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "SentimentDisposition":
        expected = {
            "disposition_id", "target_ref", "target_kind", "policy_id",
            "policy_version", "stance", "valence", "importance",
            "evidence_status", "confidence", "provenance",
            "supporting_event_refs", "created_at", "updated_at", "valid_until",
            "revision", "algorithm_version", "schema_version", "status",
            "reason_code",
        }
        if not isinstance(payload, Mapping) or set(payload) != expected:
            raise SentimentDispositionError("SentimentDisposition fields are invalid")
        try:
            return cls(
                disposition_id=payload["disposition_id"],
                target_ref=payload["target_ref"],
                target_kind=SentimentTargetKind(payload["target_kind"]),
                policy_id=payload["policy_id"],
                policy_version=payload["policy_version"],
                stance=SentimentStance(payload["stance"]),
                valence=payload["valence"],
                importance=payload["importance"],
                evidence_status=EvidenceStatus(payload["evidence_status"]),
                confidence=payload["confidence"],
                provenance=tuple(payload["provenance"]),
                supporting_event_refs=tuple(payload["supporting_event_refs"]),
                created_at=datetime.fromisoformat(payload["created_at"]),
                updated_at=datetime.fromisoformat(payload["updated_at"]),
                valid_until=datetime.fromisoformat(payload["valid_until"]),
                revision=payload["revision"],
                algorithm_version=payload["algorithm_version"],
                schema_version=payload["schema_version"],
                status=SentimentDispositionStatus(payload["status"]),
                reason_code=payload["reason_code"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, SentimentDispositionError):
                raise
            raise SentimentDispositionError(
                "invalid serialized SentimentDisposition"
            ) from exc


@dataclass(frozen=True, slots=True)
class DispositionUpdate:
    """Validated proposal awaiting an explicit store append."""

    disposition: SentimentDisposition
    expected_previous_revision: int | None
    evidence_ids: tuple[str, ...]
    reason_code: str

    def __post_init__(self) -> None:
        if not isinstance(self.disposition, SentimentDisposition):
            raise TypeError("disposition must be a SentimentDisposition")
        if self.expected_previous_revision is not None and (
            isinstance(self.expected_previous_revision, bool)
            or not isinstance(self.expected_previous_revision, int)
            or self.expected_previous_revision < 1
        ):
            raise SentimentDispositionError(
                "expected_previous_revision must be a positive integer or None"
            )
        object.__setattr__(
            self, "evidence_ids", _refs(self.evidence_ids, "evidence_ids")
        )
        object.__setattr__(
            self, "reason_code", _identifier(self.reason_code, "reason_code")
        )


@dataclass(frozen=True, slots=True)
class SentimentDispositionSnapshot:
    """Bounded aggregate snapshot suitable for the existing P10 encrypted adapter."""

    entries: tuple[SentimentDisposition, ...]
    schema_version: int = SENTIMENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        entries = tuple(self.entries)
        if len(entries) > MAX_SENTIMENT_DISPOSITIONS:
            raise SentimentStoreCapacityError(
                f"snapshot exceeds {MAX_SENTIMENT_DISPOSITIONS} revisions"
            )
        if any(not isinstance(item, SentimentDisposition) for item in entries):
            raise TypeError("entries must contain SentimentDisposition objects")
        identities = [
            (item.disposition_id, item.revision) for item in entries
        ]
        if len(identities) != len(set(identities)):
            raise SentimentDispositionError(
                "snapshot contains duplicate disposition revisions"
            )
        groups: dict[str, list[SentimentDisposition]] = {}
        for item in entries:
            groups.setdefault(item.disposition_id, []).append(item)
        for history in groups.values():
            history.sort(key=lambda item: item.revision)
            if len(history) > MAX_SENTIMENT_REVISIONS_PER_TARGET:
                raise SentimentStoreCapacityError(
                    "snapshot exceeds the per-disposition revision bound"
                )
            if [item.revision for item in history] != list(
                range(1, len(history) + 1)
            ):
                raise SentimentDispositionError(
                    "disposition history revisions must be contiguous from one"
                )
            first = history[0]
            if any(
                (item.target_ref, item.target_kind, item.policy_id, item.policy_version)
                != (first.target_ref, first.target_kind, first.policy_id, first.policy_version)
                for item in history
            ):
                raise SentimentDispositionError(
                    "disposition identity cannot change between revisions"
                )
            if any(
                later.updated_at < earlier.updated_at
                for earlier, later in zip(history, history[1:])
            ):
                raise SentimentDispositionError(
                    "disposition revision timestamps must be monotonic"
                )
        if (
            isinstance(self.schema_version, bool)
            or self.schema_version != SENTIMENT_SCHEMA_VERSION
        ):
            raise SentimentDispositionError("unsupported snapshot schema_version")
        object.__setattr__(
            self, "entries",
            tuple(sorted(entries, key=lambda item: (
                item.disposition_id, item.revision
            ))),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "entries": [item.to_dict() for item in self.entries],
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "SentimentDispositionSnapshot":
        expected = {"entries", "schema_version"}
        if not isinstance(payload, Mapping) or set(payload) != expected:
            raise SentimentDispositionError(
                "SentimentDispositionSnapshot fields are invalid"
            )
        if not isinstance(payload["entries"], (tuple, list)):
            raise SentimentDispositionError("snapshot entries must be an array")
        return cls(
            entries=tuple(
                SentimentDisposition.from_dict(item) for item in payload["entries"]
            ),
            schema_version=payload["schema_version"],
        )


@dataclass(frozen=True, slots=True)
class SentimentStoreReceipt:
    """Metadata-only result of committing one revision."""

    disposition_id: str
    revision: int
    status: SentimentDispositionStatus
    committed_at: datetime
    persisted: bool
    duplicate: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "disposition_id", _identifier(self.disposition_id, "disposition_id")
        )
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            raise SentimentStoreError("revision must be a positive integer")
        if not isinstance(self.status, SentimentDispositionStatus):
            raise SentimentStoreError("status is invalid")
        object.__setattr__(
            self, "committed_at", _aware_utc(self.committed_at, "committed_at")
        )
        if not isinstance(self.persisted, bool) or not isinstance(self.duplicate, bool):
            raise SentimentStoreError("receipt flags must be booleans")


def _stable_disposition_id(target_ref: str, policy_id: str, policy_version: str) -> str:
    raw = "\x1f".join((target_ref, policy_id, policy_version)).encode("utf-8")
    return f"disposition:{sha256(raw).hexdigest()[:32]}"


class SentimentEngine:
    """Deterministic policy evaluator for registered non-personal targets."""

    def __init__(self, registry: NonPersonalTargetRegistry) -> None:
        if not isinstance(registry, NonPersonalTargetRegistry):
            raise TypeError("registry must be a NonPersonalTargetRegistry")
        self._registry = registry

    def evaluate_with_trace(
        self,
        target_ref: NonPersonalTarget | str,
        evidence: tuple[SentimentEvidence, ...] | list[SentimentEvidence],
        policy: SentimentEvaluationPolicy,
        *,
        previous_revision: SentimentDisposition | None = None,
        evaluated_at: datetime,
    ):
        """Return the normal proposal plus a metadata-only evidence contribution trace.

        The trace is diagnostic only; it does not change stance calculation,
        confidence, storage, persistence or authorization behavior.
        """
        update = self.propose_update(
            target_ref,
            evidence,
            policy,
            previous_revision=previous_revision,
            evaluated_at=evaluated_at,
        )
        from .sentiment_trace import SentimentEvaluationResult, SentimentEvaluationTrace

        trace = SentimentEvaluationTrace.from_update(
            update, evidence, policy, evaluated_at=evaluated_at
        )
        return SentimentEvaluationResult(update=update, trace=trace)

    def propose_update(
        self,
        target_ref: NonPersonalTarget | str,
        evidence: tuple[SentimentEvidence, ...] | list[SentimentEvidence],
        policy: SentimentEvaluationPolicy,
        *,
        previous_revision: SentimentDisposition | None = None,
        evaluated_at: datetime,
    ) -> DispositionUpdate:
        if isinstance(target_ref, str):
            target = self._registry.resolve(target_ref)
            if target is None:
                raise SentimentTargetError(
                    "target_ref must resolve to an explicitly registered non-personal target"
                )
        else:
            target = self._registry.require(target_ref)
        self._registry.require(target)
        if not isinstance(policy, SentimentEvaluationPolicy):
            raise TypeError("policy must be a SentimentEvaluationPolicy")
        if not isinstance(evidence, (tuple, list)):
            raise SentimentEvidenceError("evidence must be a tuple or list")
        if len(evidence) > policy.maximum_evidence_count:
            raise SentimentEvidenceError(
                f"evidence batch exceeds policy maximum {policy.maximum_evidence_count}"
            )
        if any(not isinstance(item, SentimentEvidence) for item in evidence):
            raise TypeError("evidence must contain SentimentEvidence objects")
        timestamp = _aware_utc(evaluated_at, "evaluated_at")
        if previous_revision is not None:
            if not isinstance(previous_revision, SentimentDisposition):
                raise TypeError("previous_revision must be a SentimentDisposition")
            identity = (
                previous_revision.target_ref,
                previous_revision.target_kind,
                previous_revision.policy_id,
                previous_revision.policy_version,
            )
            expected = (
                target.target_ref, target.target_kind,
                policy.policy_id, policy.version,
            )
            if identity != expected:
                raise SentimentPolicyError(
                    "previous_revision belongs to another target or policy version"
                )
            if timestamp <= previous_revision.updated_at:
                raise SentimentPolicyError(
                    "evaluated_at must be newer than previous_revision.updated_at"
                )

        seen: set[str] = set()
        valid: list[SentimentEvidence] = []
        window_start = timestamp - timedelta(seconds=policy.evidence_window_seconds)
        allowed = frozenset(policy.allowed_statuses)
        for item in evidence:
            if item.target_ref != target.target_ref:
                raise SentimentEvidenceError(
                    "evidence target_ref does not match the registered target"
                )
            if item.evidence_id in seen:
                raise SentimentEvidenceError("evidence IDs cannot be duplicated")
            seen.add(item.evidence_id)
            if item.observed_at > timestamp:
                raise SentimentEvidenceError(
                    "future-dated evidence cannot be evaluated"
                )
            if item.observed_at < window_start or item.status not in allowed:
                continue
            valid.append(item)
        valid.sort(key=lambda item: (item.observed_at, item.evidence_id))

        sufficient = len(valid) >= policy.minimum_evidence_count
        supporting = tuple(sorted({item.event_ref for item in valid}))
        provenance_set: list[str] = []
        for item in valid:
            for ref in item.provenance:
                if ref not in provenance_set:
                    provenance_set.append(ref)
        if len(provenance_set) > MAX_SENTIMENT_PROVENANCE:
            raise SentimentEvidenceError("aggregated provenance exceeds configured bound")

        if not sufficient:
            stance = SentimentStance.UNRESOLVED
            evidence_status = EvidenceStatus.UNKNOWN
            valence = None
            importance = None
            support_refs: tuple[str, ...] = ()
        else:
            positive = sum(
                item.strength
                for item in valid
                if item.direction is SentimentDirection.SUPPORTS
            )
            negative = sum(
                item.strength
                for item in valid
                if item.direction is SentimentDirection.OPPOSES
            )
            has_positive = any(
                item.direction is SentimentDirection.SUPPORTS and item.strength > 0.0
                for item in valid
            )
            has_negative = any(
                item.direction is SentimentDirection.OPPOSES and item.strength > 0.0
                for item in valid
            )
            if has_positive and has_negative:
                if policy.contradiction_mode is ContradictionMode.PRESERVE_AMBIVALENCE:
                    stance = SentimentStance.AMBIVALENT
                elif policy.contradiction_mode is ContradictionMode.UNRESOLVED:
                    stance = SentimentStance.UNRESOLVED
                else:
                    net = positive - negative
                    total = positive + negative
                    ratio = abs(net) / total if total > 0 else 0.0
                    if ratio < policy.dominance_threshold or total <= 0:
                        stance = SentimentStance.UNRESOLVED
                    else:
                        stance = (
                            SentimentStance.POSITIVE
                            if net > 0
                            else SentimentStance.NEGATIVE
                        )
            elif has_positive:
                stance = SentimentStance.POSITIVE
            elif has_negative:
                stance = SentimentStance.NEGATIVE
            else:
                stance = SentimentStance.UNRESOLVED

            priority = {
                EvidenceStatus.OBSERVED: 0,
                EvidenceStatus.DERIVED: 1,
                EvidenceStatus.INFERRED: 2,
                EvidenceStatus.UNKNOWN: 3,
            }
            evidence_status = max(
                (item.status for item in valid), key=priority.__getitem__
            )
            total = positive + negative
            valence = (
                (positive - negative) / total
                if policy.emit_valence and total > 0
                else None
            )
            importance = (
                max(item.importance for item in valid)
                if policy.emit_importance
                and all(item.importance is not None for item in valid)
                else None
            )
            support_refs = supporting

        if not sufficient:
            provenance = tuple(sorted(set(provenance_set)))
        else:
            provenance = tuple(sorted(set(provenance_set)))
        disposition_id = _stable_disposition_id(
            target.target_ref, policy.policy_id, policy.version
        )
        previous = previous_revision
        if previous is not None and previous.status in (
            SentimentDispositionStatus.EXPIRED,
            SentimentDispositionStatus.RETRACTED,
        ):
            new_event_refs = set(supporting) - set(previous.supporting_event_refs)
            if not new_event_refs:
                raise SentimentEvidenceError(
                    "reactivating an expired or retracted disposition requires new supporting evidence"
                )
        revision = previous.revision + 1 if previous is not None else 1
        created_at = previous.created_at if previous is not None else timestamp
        disposition = SentimentDisposition(
            disposition_id=disposition_id,
            target_ref=target.target_ref,
            target_kind=target.target_kind,
            policy_id=policy.policy_id,
            policy_version=policy.version,
            stance=stance,
            valence=valence,
            importance=importance,
            evidence_status=evidence_status,
            confidence=None,
            provenance=provenance,
            supporting_event_refs=support_refs,
            created_at=created_at,
            updated_at=timestamp,
            valid_until=timestamp + timedelta(seconds=policy.validity_seconds),
            revision=revision,
            status=SentimentDispositionStatus.ACTIVE,
        )
        reason = (
            "evidence_insufficient"
            if stance is SentimentStance.UNRESOLVED
            else "policy_evaluation"
        )
        return DispositionUpdate(
            disposition=disposition,
            expected_previous_revision=(
                previous.revision if previous is not None else None
            ),
            evidence_ids=tuple(item.evidence_id for item in valid),
            reason_code=reason,
        )


class SentimentStore:
    """Bounded append-only revision store with optional P10 encrypted persistence."""

    def __init__(
        self,
        registry: NonPersonalTargetRegistry,
        *,
        persistence: object | None = None,
    ) -> None:
        if not isinstance(registry, NonPersonalTargetRegistry):
            raise TypeError("registry must be a NonPersonalTargetRegistry")
        self._registry = registry
        self._persistence = None
        self._lock = RLock()
        self._entries: dict[str, list[SentimentDisposition]] = {}
        if persistence is not None:
            from ..persistence import (
                EFESStateKind,
                EFESStatePersistence,
                EFESStatePersistenceError,
            )
            if not isinstance(persistence, EFESStatePersistence):
                raise TypeError("persistence must be an EFESStatePersistence")
            if not persistence.allows(EFESStateKind.SENTIMENT_DISPOSITIONS):
                from ..persistence import EFESStatePersistenceNotAllowedError
                raise EFESStatePersistenceNotAllowedError(
                    "sentiment_dispositions must be explicitly added to the P10 allowlist"
                )
            self._persistence = persistence
            try:
                snapshot = persistence.load(EFESStateKind.SENTIMENT_DISPOSITIONS)
            except EFESStatePersistenceError as exc:
                raise SentimentStorePersistenceError(
                    "could not load encrypted sentiment dispositions"
                ) from exc
            if snapshot is not None:
                if not isinstance(snapshot, SentimentDispositionSnapshot):
                    raise SentimentStorePersistenceError(
                        "P10 returned an incompatible sentiment snapshot"
                    )
                self._load_snapshot(snapshot)

    @property
    def persisted(self) -> bool:
        return self._persistence is not None

    @property
    def snapshot(self) -> SentimentDispositionSnapshot:
        with self._lock:
            return self._snapshot(self._entries)

    def append_revision(self, update: DispositionUpdate) -> SentimentStoreReceipt:
        if not isinstance(update, DispositionUpdate):
            raise TypeError("update must be a DispositionUpdate")
        disposition = update.disposition
        expected_disposition_id = _stable_disposition_id(
            disposition.target_ref, disposition.policy_id, disposition.policy_version
        )
        if disposition.disposition_id != expected_disposition_id:
            raise SentimentStoreConflictError(
                "disposition ID is not derived from the target/policy identity"
            )
        target = self._registry.resolve(disposition.target_ref)
        if target is None or target.target_kind is not disposition.target_kind:
            raise SentimentTargetError(
                "disposition target must remain registered with its original kind"
            )
        if disposition.status is not SentimentDispositionStatus.ACTIVE:
            raise SentimentStoreError(
                "proposed disposition revisions must have ACTIVE status"
            )
        with self._lock:
            entries = {key: list(value) for key, value in self._entries.items()}
            history = entries.get(disposition.disposition_id, [])
            existing_revision = next(
                (item for item in history if item.revision == disposition.revision),
                None,
            )
            if existing_revision is not None:
                if existing_revision.to_dict() != disposition.to_dict():
                    raise SentimentStoreConflictError(
                        "same disposition revision was submitted with different content"
                    )
                return SentimentStoreReceipt(
                    disposition.disposition_id,
                    disposition.revision,
                    disposition.status,
                    disposition.updated_at,
                    self.persisted,
                    duplicate=True,
                )
            current = history[-1] if history else None
            expected = update.expected_previous_revision
            if current is None:
                if expected is not None or disposition.revision != 1:
                    raise SentimentStoreConflictError(
                        "initial disposition revision does not match empty store state"
                    )
            else:
                if expected != current.revision:
                    raise SentimentStoreConflictError(
                        "disposition update was computed from a stale previous revision"
                    )
                if disposition.revision != current.revision + 1:
                    raise SentimentStoreConflictError(
                        "disposition revision must increase by exactly one"
                    )
                if disposition.updated_at <= current.updated_at:
                    raise SentimentStoreConflictError(
                        "disposition update timestamp must be strictly monotonic"
                    )
                if current.status in (
                    SentimentDispositionStatus.RETRACTED,
                    SentimentDispositionStatus.EXPIRED,
                ):
                    if (
                        current.status is SentimentDispositionStatus.EXPIRED
                        and disposition.updated_at <= current.valid_until
                    ):
                        raise SentimentStoreConflictError(
                            "expired dispositions require fresh evidence after validity"
                        )
                    prior_event_refs = {
                        ref for item in history for ref in item.supporting_event_refs
                    }
                    if not (
                        set(disposition.supporting_event_refs) - prior_event_refs
                    ):
                        raise SentimentStoreConflictError(
                            "reactivation requires a new supporting event reference"
                        )
            if len(history) >= MAX_SENTIMENT_REVISIONS_PER_TARGET:
                raise SentimentStoreCapacityError(
                    "disposition revision history reached its configured bound"
                )
            history.append(disposition)
            entries[disposition.disposition_id] = history
            self._commit(entries, committed_at=disposition.updated_at)
            return SentimentStoreReceipt(
                disposition.disposition_id,
                disposition.revision,
                disposition.status,
                disposition.updated_at,
                self.persisted,
            )

    def retrieve(
        self,
        target_ref: str,
        *,
        policy_id: str | None = None,
        include_history: bool = False,
        at: datetime | None = None,
    ) -> tuple[SentimentDisposition, ...]:
        self._require_registered_ref(target_ref)
        if policy_id is not None:
            _identifier(policy_id, "policy_id")
        if not isinstance(include_history, bool):
            raise SentimentStoreError("include_history must be boolean")
        timestamp = _aware_utc(at, "at") if at is not None else None
        with self._lock:
            selected = [
                item
                for history in self._entries.values()
                for item in history
                if item.target_ref == target_ref
                and (policy_id is None or item.policy_id == policy_id)
            ]
            if include_history:
                result = []
                latest_by_id = {
                    history[-1].disposition_id: history[-1]
                    for history in self._entries.values()
                    if history and history[-1].target_ref == target_ref
                }
                for item in selected:
                    latest = latest_by_id[item.disposition_id]
                    if item.revision < latest.revision and item.status is SentimentDispositionStatus.ACTIVE:
                        item = replace(item, status=SentimentDispositionStatus.SUPERSEDED)
                    if (
                        timestamp is not None
                        and item.revision == latest.revision
                        and item.status is SentimentDispositionStatus.ACTIVE
                        and item.valid_until <= timestamp
                    ):
                        item = replace(
                            item,
                            status=SentimentDispositionStatus.EXPIRED,
                            reason_code="validity_elapsed",
                        )
                    result.append(item)
                return tuple(sorted(result, key=lambda item: (
                    item.policy_id, item.revision
                )))
            latest: dict[str, SentimentDisposition] = {}
            for item in selected:
                if item.disposition_id not in latest or item.revision > latest[item.disposition_id].revision:
                    latest[item.disposition_id] = item
            values = []
            for item in latest.values():
                if (
                    timestamp is not None
                    and item.status is SentimentDispositionStatus.ACTIVE
                    and item.valid_until <= timestamp
                ):
                    item = replace(
                        item,
                        status=SentimentDispositionStatus.EXPIRED,
                        reason_code="validity_elapsed",
                    )
                values.append(item)
            return tuple(sorted(values, key=lambda item: item.policy_id))

    def get_history(self, disposition_id: str) -> tuple[SentimentDisposition, ...]:
        reference = _identifier(disposition_id, "disposition_id")
        with self._lock:
            history = tuple(self._entries.get(reference, ()))
            if not history:
                return ()
            latest_revision = history[-1].revision
            return tuple(
                replace(item, status=SentimentDispositionStatus.SUPERSEDED)
                if item.revision < latest_revision
                and item.status is SentimentDispositionStatus.ACTIVE
                else item
                for item in history
            )

    def retract(
        self,
        disposition_id: str,
        *,
        reason_code: str,
        retracted_at: datetime,
    ) -> SentimentStoreReceipt:
        reference = _identifier(disposition_id, "disposition_id")
        reason = _identifier(reason_code, "reason_code")
        timestamp = _aware_utc(retracted_at, "retracted_at")
        with self._lock:
            history = self._entries.get(reference)
            if not history:
                raise SentimentStoreError("disposition does not exist")
            current = history[-1]
            if current.status is not SentimentDispositionStatus.ACTIVE:
                raise SentimentStoreError("only ACTIVE dispositions can be retracted")
            if timestamp <= current.updated_at:
                raise SentimentStoreConflictError("retraction timestamp must be newer")
            retracted = replace(
                current,
                revision=current.revision + 1,
                updated_at=timestamp,
                status=SentimentDispositionStatus.RETRACTED,
                reason_code=reason,
            )
            entries = {key: list(value) for key, value in self._entries.items()}
            entries[reference].append(retracted)
            self._commit(entries, committed_at=timestamp)
            return SentimentStoreReceipt(
                reference, retracted.revision, retracted.status,
                timestamp, self.persisted,
            )

    def expire_due(self, *, at: datetime) -> tuple[SentimentStoreReceipt, ...]:
        timestamp = _aware_utc(at, "at")
        with self._lock:
            entries = {key: list(value) for key, value in self._entries.items()}
            due: list[SentimentDisposition] = []
            for history in entries.values():
                if not history:
                    continue
                current = history[-1]
                if (
                    current.status is SentimentDispositionStatus.ACTIVE
                    and current.valid_until <= timestamp
                ):
                    due.append(replace(
                        current,
                        revision=current.revision + 1,
                        updated_at=timestamp,
                        status=SentimentDispositionStatus.EXPIRED,
                        reason_code="validity_elapsed",
                    ))
            if not due:
                return ()
            for item in due:
                entries[item.disposition_id].append(item)
            self._commit(entries, committed_at=timestamp)
            return tuple(
                SentimentStoreReceipt(
                    item.disposition_id, item.revision, item.status,
                    timestamp, self.persisted,
                )
                for item in due
            )

    def export_target(
        self, target_ref: str, *, policy_id: str | None = None
    ) -> SentimentDispositionSnapshot:
        self._require_registered_ref(target_ref)
        if policy_id is not None:
            _identifier(policy_id, "policy_id")
        # Export canonical persisted revisions, not read-time SUPERSEDED overlays.
        with self._lock:
            canonical = tuple(
                item
                for history in self._entries.values()
                for item in history
                if item.target_ref == target_ref
                and (policy_id is None or item.policy_id == policy_id)
            )
        return SentimentDispositionSnapshot(canonical)

    def delete_all(self) -> bool:
        """Explicitly erase the complete disposition store and P10 logical record."""
        with self._lock:
            had_entries = bool(self._entries)
            removed_persisted = False
            if self._persistence is not None:
                from ..persistence import (
                    EFESStateKind,
                    EFESStatePersistenceError,
                )
                try:
                    removed_persisted = self._persistence.delete(
                        EFESStateKind.SENTIMENT_DISPOSITIONS
                    )
                except EFESStatePersistenceError as exc:
                    raise SentimentStorePersistenceError(
                        "could not delete encrypted disposition state"
                    ) from exc
            self._entries = {}
            return had_entries or removed_persisted

    def _load_snapshot(self, snapshot: SentimentDispositionSnapshot) -> None:
        staged: dict[str, list[SentimentDisposition]] = {}
        for item in snapshot.entries:
            registered = self._registry.resolve(item.target_ref)
            if registered is None or registered.target_kind is not item.target_kind:
                raise SentimentStorePersistenceError(
                    "persisted disposition references a target not registered by this application"
                )
            staged.setdefault(item.disposition_id, []).append(item)
        self._entries = {
            key: sorted(value, key=lambda item: item.revision)
            for key, value in staged.items()
        }

    def _commit(
        self,
        entries: dict[str, list[SentimentDisposition]],
        *,
        committed_at: datetime,
    ) -> None:
        snapshot = self._snapshot(entries)
        encoded = json.dumps(
            snapshot.to_dict(), ensure_ascii=False,
            separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")
        if len(encoded) > MAX_SENTIMENT_SNAPSHOT_BYTES:
            raise SentimentStoreCapacityError(
                "sentiment snapshot exceeds configured JSON size bound"
            )
        if self._persistence is not None:
            from ..persistence import (
                EFESStateKind,
                EFESStatePersistenceError,
            )
            try:
                self._persistence.save(
                    EFESStateKind.SENTIMENT_DISPOSITIONS, snapshot
                )
            except EFESStatePersistenceError as exc:
                raise SentimentStorePersistenceError(
                    "encrypted disposition commit failed"
                ) from exc
        self._entries = entries

    def _snapshot(
        self, entries: dict[str, list[SentimentDisposition]]
    ) -> SentimentDispositionSnapshot:
        flat = tuple(
            item for key in sorted(entries)
            for item in sorted(entries[key], key=lambda value: value.revision)
        )
        return SentimentDispositionSnapshot(flat)

    def _require_registered_ref(self, target_ref: str) -> NonPersonalTarget:
        target = self._registry.resolve(target_ref)
        if target is None:
            raise SentimentTargetError("target_ref is not registered")
        return target


__all__ = [
    "SENTIMENT_SCHEMA_VERSION",
    "SENTIMENT_ENGINE_ID",
    "SENTIMENT_ALGORITHM_VERSION",
    "SENTIMENT_STORE_ID",
    "MAX_SENTIMENT_TARGETS",
    "MAX_SENTIMENT_EVIDENCE",
    "MAX_SENTIMENT_REVISIONS_PER_TARGET",
    "MAX_SENTIMENT_DISPOSITIONS",
    "MAX_SENTIMENT_PROVENANCE",
    "SentimentDispositionError",
    "SentimentTargetError",
    "SentimentPolicyError",
    "SentimentEvidenceError",
    "SentimentStoreError",
    "SentimentStoreConflictError",
    "SentimentStoreCapacityError",
    "SentimentStorePersistenceError",
    "SentimentTargetKind",
    "SentimentStance",
    "SentimentDirection",
    "ContradictionMode",
    "SentimentDispositionStatus",
    "NonPersonalTarget",
    "NonPersonalTargetRegistry",
    "SentimentEvidence",
    "SentimentEvaluationPolicy",
    "SentimentDisposition",
    "DispositionUpdate",
    "SentimentDispositionSnapshot",
    "SentimentStoreReceipt",
    "SentimentEngine",
    "SentimentStore",
]
