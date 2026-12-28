"""Explicit operational metrics and needs for HEA resource/task scheduling.

OperationalNeed is a scheduler signal, not an emotion or physiological state.
Providers are registered as metadata; this module does not collect telemetry.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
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

OPERATIONAL_NEED_SCHEMA_VERSION = 1
OPERATIONAL_NEED_ENGINE_ID = "hea.operational_need_engine"
OPERATIONAL_NEED_ALGORITHM_VERSION = "hea-operational-need-v1"
MAX_OPERATIONAL_PROVIDERS = 64
MAX_PROVIDER_METRICS = 8
MAX_OPERATIONAL_SAMPLES = 512
MAX_OPERATIONAL_POLICIES = 128
MAX_OPERATIONAL_NEEDS = 256
MAX_OPERATIONAL_PROVENANCE = 128
_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_PERSONAL_SEGMENTS = frozenset({
    "user", "person", "human", "account", "identity", "customer",
    "relationship", "profile", "patient", "employee",
})


class OperationalNeedError(ValueError):
    """Base error for operational need contracts and providers."""


class OperationalProviderError(OperationalNeedError):
    """Raised for missing, conflicting or unauthorized provider metadata."""


class OperationalMetricError(OperationalNeedError):
    """Raised for invalid operational metric samples."""


class OperationalPolicyError(OperationalNeedError):
    """Raised for invalid metric policies."""


class OperationalCompatibilityError(OperationalNeedError):
    """Raised when a schema or algorithm is unsupported."""


class OperationalCapacityError(OperationalNeedError):
    """Raised when an operational need bound is exceeded."""


class OperationalMetricId(str, Enum):
    MEMORY_AVAILABLE_BYTES = "resource.memory.available_bytes"
    CPU_LOAD_PERCENT = "resource.cpu.load_percent"
    STORAGE_AVAILABLE_BYTES = "resource.storage.available_bytes"
    BATTERY_LEVEL_PERCENT = "resource.power.battery_percent"
    THERMAL_TEMPERATURE_C = "resource.thermal.temperature_celsius"
    TASKS_INCOMPLETE_COUNT = "task.incomplete.count"
    INPUTS_MISSING_COUNT = "input.required.missing_count"
    REVIEW_ITEMS_PENDING_COUNT = "review.pending.count"


_METRIC_UNITS = {
    OperationalMetricId.MEMORY_AVAILABLE_BYTES: ("bytes", 0.0, float(2**63 - 1)),
    OperationalMetricId.CPU_LOAD_PERCENT: ("percent", 0.0, 100.0),
    OperationalMetricId.STORAGE_AVAILABLE_BYTES: ("bytes", 0.0, float(2**63 - 1)),
    OperationalMetricId.BATTERY_LEVEL_PERCENT: ("percent", 0.0, 100.0),
    OperationalMetricId.THERMAL_TEMPERATURE_C: ("celsius", -100.0, 250.0),
    OperationalMetricId.TASKS_INCOMPLETE_COUNT: ("count", 0.0, 1_000_000_000.0),
    OperationalMetricId.INPUTS_MISSING_COUNT: ("count", 0.0, 1_000_000_000.0),
    OperationalMetricId.REVIEW_ITEMS_PENDING_COUNT: ("count", 0.0, 1_000_000_000.0),
}


def _id(value: object, field: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise OperationalNeedError(f"{field} must be a safe identifier")
    return value


def _target(value: object) -> str:
    ref = _id(value, "target_ref")
    segments = {x.casefold() for x in re.split(r"[:/.]", ref)}
    if segments & _PERSONAL_SEGMENTS:
        raise OperationalNeedError("personal/account/relationship target namespaces are not permitted")
    return ref


def _utc(value: object, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise OperationalNeedError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _number(value: object, field: str, minimum: float, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise OperationalNeedError(f"{field} must be numeric")
    try:
        numeric = float(value)
    except (OverflowError, ValueError) as exc:
        raise OperationalNeedError(f"{field} is outside the numeric range") from exc
    if not math.isfinite(numeric) or not minimum <= numeric <= maximum:
        raise OperationalNeedError(f"{field} must be finite and within bounds")
    return numeric


def _refs(value: object, field: str) -> tuple[str, ...]:
    if not isinstance(value, (tuple, list)):
        raise OperationalNeedError(f"{field} must be a tuple/list")
    result = tuple(_id(x, field) for x in value)
    if len(result) > MAX_OPERATIONAL_PROVENANCE or len(result) != len(set(result)):
        raise OperationalCapacityError(f"{field} contains duplicates or exceeds its bound")
    return tuple(sorted(result))


def _metric_bounds(metric: OperationalMetricId) -> tuple[str, float, float]:
    if not isinstance(metric, OperationalMetricId):
        raise OperationalMetricError("metric_id must be an OperationalMetricId")
    return _METRIC_UNITS[metric]


def _metric_number(value: object, field: str, metric: OperationalMetricId) -> float:
    unit, minimum, maximum = _metric_bounds(metric)
    numeric = _number(value, field, minimum, maximum)
    if unit == "count" and not numeric.is_integer():
        raise OperationalMetricError(f"{field} must be an integer count")
    return numeric


@dataclass(frozen=True, slots=True)
class OperationalMetricProviderDescriptor:
    provider_id: str
    supported_metrics: tuple[OperationalMetricId, ...]
    registered_by: str
    approval_ref: str
    registered_at: datetime
    schema_version: int = OPERATIONAL_NEED_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "provider_id", _id(self.provider_id, "provider_id"))
        object.__setattr__(self, "registered_by", _id(self.registered_by, "registered_by"))
        object.__setattr__(self, "approval_ref", _id(self.approval_ref, "approval_ref"))
        metrics = tuple(self.supported_metrics)
        if not metrics or len(metrics) > MAX_PROVIDER_METRICS or any(not isinstance(x, OperationalMetricId) for x in metrics):
            raise OperationalProviderError("supported_metrics must be a non-empty bounded metric list")
        if len(metrics) != len(set(metrics)):
            raise OperationalProviderError("supported_metrics cannot contain duplicates")
        object.__setattr__(self, "supported_metrics", tuple(sorted(metrics, key=lambda x: x.value)))
        object.__setattr__(self, "registered_at", _utc(self.registered_at, "registered_at"))
        if isinstance(self.schema_version, bool) or self.schema_version != OPERATIONAL_NEED_SCHEMA_VERSION:
            raise OperationalCompatibilityError("unsupported provider descriptor schema")

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "supported_metrics": [x.value for x in self.supported_metrics],
            "registered_by": self.registered_by, "approval_ref": self.approval_ref,
            "registered_at": self.registered_at.isoformat(), "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "OperationalMetricProviderDescriptor":
        fields = {"provider_id", "supported_metrics", "registered_by", "approval_ref", "registered_at", "schema_version"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise OperationalProviderError("provider descriptor fields are invalid")
        return cls(
            payload["provider_id"], tuple(OperationalMetricId(x) for x in payload["supported_metrics"]),
            payload["registered_by"], payload["approval_ref"],
            datetime.fromisoformat(payload["registered_at"]), payload["schema_version"],
        )


class OperationalMetricProviderRegistry:
    """Host-owned metadata registry; provider code is never called by this registry."""

    def __init__(self, *, max_providers: int = MAX_OPERATIONAL_PROVIDERS) -> None:
        if isinstance(max_providers, bool) or not isinstance(max_providers, int) or not 1 <= max_providers <= MAX_OPERATIONAL_PROVIDERS:
            raise OperationalCapacityError("max_providers is outside supported bounds")
        self._max_providers = max_providers
        self._providers: dict[str, OperationalMetricProviderDescriptor] = {}
        self._lock = RLock()

    def register(
        self, provider_id: str, supported_metrics: tuple[OperationalMetricId, ...] | list[OperationalMetricId],
        *, registered_by: str, approval_ref: str, registered_at: datetime,
    ) -> OperationalMetricProviderDescriptor:
        descriptor = OperationalMetricProviderDescriptor(
            provider_id, tuple(supported_metrics), registered_by, approval_ref, registered_at,
        )
        with self._lock:
            existing = self._providers.get(descriptor.provider_id)
            if existing is not None:
                if existing != descriptor:
                    raise OperationalProviderError("provider is already registered with different metadata")
                return existing
            if len(self._providers) >= self._max_providers:
                raise OperationalCapacityError("provider registry capacity reached")
            self._providers[descriptor.provider_id] = descriptor
            return descriptor

    def resolve(self, provider_id: str) -> OperationalMetricProviderDescriptor | None:
        with self._lock:
            return self._providers.get(provider_id)

    def require(self, provider_id: str, metric_id: OperationalMetricId) -> OperationalMetricProviderDescriptor:
        descriptor = self.resolve(provider_id)
        if descriptor is None:
            raise OperationalProviderError("provider is not explicitly registered")
        if metric_id not in descriptor.supported_metrics:
            raise OperationalProviderError("provider is not approved for this metric")
        return descriptor

    @property
    def providers(self) -> tuple[OperationalMetricProviderDescriptor, ...]:
        with self._lock:
            return tuple(sorted(self._providers.values(), key=lambda x: x.provider_id))


@dataclass(frozen=True, slots=True)
class OperationalMetricSample:
    sample_id: str
    provider_id: str
    metric_id: OperationalMetricId
    target_ref: str
    value: float | None
    unit: str
    evidence_status: EvidenceStatus
    observed_at: datetime
    provenance: tuple[str, ...]
    schema_version: int = OPERATIONAL_NEED_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "sample_id", _id(self.sample_id, "sample_id"))
        object.__setattr__(self, "provider_id", _id(self.provider_id, "provider_id"))
        object.__setattr__(self, "target_ref", _target(self.target_ref))
        unit, minimum, maximum = _metric_bounds(self.metric_id)
        if self.unit != unit:
            raise OperationalMetricError(f"{self.metric_id.value} requires unit {unit}")
        if not isinstance(self.evidence_status, EvidenceStatus):
            raise OperationalMetricError("evidence_status is invalid")
        object.__setattr__(self, "observed_at", _utc(self.observed_at, "observed_at"))
        refs = _refs(self.provenance, "provenance")
        if self.evidence_status is EvidenceStatus.UNKNOWN:
            if self.value is not None or refs:
                raise OperationalMetricError("UNKNOWN samples require value=None and empty provenance")
        else:
            if self.value is None:
                raise OperationalMetricError("known samples require a value")
            object.__setattr__(self, "value", _metric_number(self.value, "value", self.metric_id))
            if not refs:
                raise OperationalMetricError("known samples require provenance")
        object.__setattr__(self, "provenance", refs)
        if isinstance(self.schema_version, bool) or self.schema_version != OPERATIONAL_NEED_SCHEMA_VERSION:
            raise OperationalCompatibilityError("unsupported metric sample schema")

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_id": self.sample_id, "provider_id": self.provider_id,
            "metric_id": self.metric_id.value, "target_ref": self.target_ref,
            "value": self.value, "unit": self.unit,
            "evidence_status": self.evidence_status.value,
            "observed_at": self.observed_at.isoformat(), "provenance": list(self.provenance),
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "OperationalMetricSample":
        fields = {"sample_id","provider_id","metric_id","target_ref","value","unit","evidence_status","observed_at","provenance","schema_version"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise OperationalMetricError("metric sample fields are invalid")
        return cls(
            payload["sample_id"], payload["provider_id"], OperationalMetricId(payload["metric_id"]),
            payload["target_ref"], payload["value"], payload["unit"],
            EvidenceStatus(payload["evidence_status"]), datetime.fromisoformat(payload["observed_at"]),
            tuple(payload["provenance"]), payload["schema_version"],
        )


@dataclass(frozen=True, slots=True)
class OperationalMetricSnapshot:
    provider_id: str
    captured_at: datetime
    samples: tuple[OperationalMetricSample, ...]
    schema_version: int = OPERATIONAL_NEED_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "provider_id", _id(self.provider_id, "provider_id"))
        object.__setattr__(self, "captured_at", _utc(self.captured_at, "captured_at"))
        samples = tuple(self.samples)
        if len(samples) > MAX_OPERATIONAL_SAMPLES or any(not isinstance(x, OperationalMetricSample) for x in samples):
            raise OperationalCapacityError("metric snapshot samples are invalid or exceed the bound")
        if any(x.provider_id != self.provider_id for x in samples):
            raise OperationalProviderError("snapshot cannot mix metric providers")
        if any(x.observed_at > self.captured_at for x in samples):
            raise OperationalMetricError("sample timestamp cannot be later than snapshot capture")
        ids = [x.sample_id for x in samples]
        if len(ids) != len(set(ids)):
            raise OperationalMetricError("sample IDs must be unique within a snapshot")
        metric_targets = [(x.metric_id, x.target_ref) for x in samples]
        if len(metric_targets) != len(set(metric_targets)):
            raise OperationalMetricError("snapshot cannot contain multiple samples for the same metric/target")
        object.__setattr__(self, "samples", tuple(sorted(samples, key=lambda x: (x.metric_id.value, x.target_ref, x.sample_id))))
        if isinstance(self.schema_version, bool) or self.schema_version != OPERATIONAL_NEED_SCHEMA_VERSION:
            raise OperationalCompatibilityError("unsupported metric snapshot schema")

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider_id": self.provider_id, "captured_at": self.captured_at.isoformat(),
            "samples": [x.to_dict() for x in self.samples], "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "OperationalMetricSnapshot":
        fields = {"provider_id","captured_at","samples","schema_version"}
        if not isinstance(payload, Mapping) or set(payload) != fields or not isinstance(payload["samples"], (tuple, list)):
            raise OperationalMetricError("metric snapshot fields are invalid")
        return cls(
            payload["provider_id"], datetime.fromisoformat(payload["captured_at"]),
            tuple(OperationalMetricSample.from_dict(x) for x in payload["samples"]),
            payload["schema_version"],
        )


@dataclass(frozen=True, slots=True)
class OperationalNeedPolicy:
    policy_id: str
    version: str
    metric_id: OperationalMetricId
    target_ref: str
    desired_min: float
    desired_max: float
    priority: float
    urgency: float
    ttl_seconds: float
    stale_after_seconds: float
    allowed_evidence_statuses: tuple[EvidenceStatus, ...] = (
        EvidenceStatus.OBSERVED, EvidenceStatus.DERIVED,
    )
    emit_unknown: bool = True
    schema_version: int = OPERATIONAL_NEED_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "policy_id", _id(self.policy_id, "policy_id"))
        object.__setattr__(self, "version", _id(self.version, "version"))
        object.__setattr__(self, "target_ref", _target(self.target_ref))
        unit, minimum, maximum = _metric_bounds(self.metric_id)
        lower = _metric_number(self.desired_min, "desired_min", self.metric_id)
        upper = _metric_number(self.desired_max, "desired_max", self.metric_id)
        if lower >= upper:
            raise OperationalPolicyError("desired_min must be below desired_max")
        object.__setattr__(self, "desired_min", lower)
        object.__setattr__(self, "desired_max", upper)
        object.__setattr__(self, "priority", _number(self.priority, "priority", 0.0, 1.0))
        object.__setattr__(self, "urgency", _number(self.urgency, "urgency", 0.0, 1.0))
        ttl = _number(self.ttl_seconds, "ttl_seconds", 1.0, 86_400.0)
        stale = _number(self.stale_after_seconds, "stale_after_seconds", 1.0, 31_536_000.0)
        object.__setattr__(self, "ttl_seconds", ttl)
        object.__setattr__(self, "stale_after_seconds", stale)
        statuses = tuple(self.allowed_evidence_statuses)
        if not statuses or any(not isinstance(x, EvidenceStatus) for x in statuses) or len(statuses) != len(set(statuses)):
            raise OperationalPolicyError("allowed_evidence_statuses must be unique EvidenceStatus values")
        if not isinstance(self.emit_unknown, bool):
            raise OperationalPolicyError("emit_unknown must be boolean")
        object.__setattr__(self, "allowed_evidence_statuses", statuses)
        if isinstance(self.schema_version, bool) or self.schema_version != OPERATIONAL_NEED_SCHEMA_VERSION:
            raise OperationalCompatibilityError("unsupported operational policy schema")

    @property
    def unit(self) -> str:
        return _metric_bounds(self.metric_id)[0]

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id, "version": self.version,
            "metric_id": self.metric_id.value, "target_ref": self.target_ref,
            "desired_min": self.desired_min, "desired_max": self.desired_max,
            "priority": self.priority, "urgency": self.urgency,
            "ttl_seconds": self.ttl_seconds, "stale_after_seconds": self.stale_after_seconds,
            "allowed_evidence_statuses": [x.value for x in self.allowed_evidence_statuses],
            "emit_unknown": self.emit_unknown, "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "OperationalNeedPolicy":
        fields = {"policy_id","version","metric_id","target_ref","desired_min","desired_max","priority","urgency","ttl_seconds","stale_after_seconds","allowed_evidence_statuses","emit_unknown","schema_version"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise OperationalPolicyError("operational policy fields are invalid")
        return cls(
            payload["policy_id"], payload["version"], OperationalMetricId(payload["metric_id"]),
            payload["target_ref"], payload["desired_min"], payload["desired_max"],
            payload["priority"], payload["urgency"], payload["ttl_seconds"], payload["stale_after_seconds"],
            tuple(EvidenceStatus(x) for x in payload["allowed_evidence_statuses"]),
            payload["emit_unknown"], payload["schema_version"],
        )


@dataclass(frozen=True, slots=True)
class OperationalNeed:
    need_id: str
    source: str
    target_ref: str
    metric_id: OperationalMetricId
    current_value: float | None
    desired_min: float
    desired_max: float
    unit: str
    priority: float
    urgency: float
    evidence_status: EvidenceStatus
    provenance: tuple[str, ...]
    created_at: datetime
    expires_at: datetime
    policy_id: str
    policy_version: str
    reason_code: str
    schema_version: int = OPERATIONAL_NEED_SCHEMA_VERSION
    algorithm_version: str = OPERATIONAL_NEED_ALGORITHM_VERSION

    def __post_init__(self) -> None:
        for name in ("need_id","source","policy_id","policy_version","reason_code","algorithm_version"):
            object.__setattr__(self, name, _id(getattr(self, name), name))
        object.__setattr__(self, "target_ref", _target(self.target_ref))
        unit, minimum, maximum = _metric_bounds(self.metric_id)
        if self.unit != unit:
            raise OperationalMetricError("need unit does not match metric")
        low = _metric_number(self.desired_min, "desired_min", self.metric_id)
        high = _metric_number(self.desired_max, "desired_max", self.metric_id)
        if low >= high:
            raise OperationalPolicyError("need desired range is invalid")
        object.__setattr__(self, "desired_min", low)
        object.__setattr__(self, "desired_max", high)
        object.__setattr__(self, "priority", _number(self.priority, "priority", 0.0, 1.0))
        object.__setattr__(self, "urgency", _number(self.urgency, "urgency", 0.0, 1.0))
        if not isinstance(self.evidence_status, EvidenceStatus):
            raise OperationalNeedError("evidence_status is invalid")
        refs = _refs(self.provenance, "provenance")
        if self.evidence_status is EvidenceStatus.UNKNOWN:
            if self.current_value is not None or refs:
                raise OperationalNeedError("UNKNOWN need cannot claim a value or supporting provenance")
        else:
            if self.current_value is None:
                raise OperationalNeedError("known need must include current_value")
            object.__setattr__(self, "current_value", _metric_number(self.current_value, "current_value", self.metric_id))
            if not refs:
                raise OperationalNeedError("known need requires provenance")
        object.__setattr__(self, "provenance", refs)
        created = _utc(self.created_at, "created_at")
        expires = _utc(self.expires_at, "expires_at")
        if expires <= created:
            raise OperationalNeedError("expires_at must be later than created_at")
        object.__setattr__(self, "created_at", created)
        object.__setattr__(self, "expires_at", expires)
        if isinstance(self.schema_version, bool) or self.schema_version != OPERATIONAL_NEED_SCHEMA_VERSION:
            raise OperationalCompatibilityError("unsupported OperationalNeed schema")
        expected_id = _need_identity_from_fields(
            source=self.source, target_ref=self.target_ref, metric_id=self.metric_id,
            current_value=self.current_value, desired_min=self.desired_min,
            desired_max=self.desired_max, unit=self.unit, priority=self.priority,
            urgency=self.urgency, evidence_status=self.evidence_status,
            provenance=self.provenance, created_at=created, expires_at=expires,
            policy_id=self.policy_id, policy_version=self.policy_version,
            reason_code=self.reason_code, schema_version=self.schema_version,
            algorithm_version=self.algorithm_version,
        )
        if self.need_id != expected_id:
            raise OperationalNeedError("need_id does not match need content")

    def to_dict(self) -> dict[str, Any]:
        return {
            "need_id": self.need_id, "source": self.source, "target_ref": self.target_ref,
            "metric_id": self.metric_id.value, "current_value": self.current_value,
            "desired_min": self.desired_min, "desired_max": self.desired_max, "unit": self.unit,
            "priority": self.priority, "urgency": self.urgency,
            "evidence_status": self.evidence_status.value, "provenance": list(self.provenance),
            "created_at": self.created_at.isoformat(), "expires_at": self.expires_at.isoformat(),
            "policy_id": self.policy_id, "policy_version": self.policy_version,
            "reason_code": self.reason_code, "schema_version": self.schema_version,
            "algorithm_version": self.algorithm_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "OperationalNeed":
        fields = {"need_id","source","target_ref","metric_id","current_value","desired_min","desired_max","unit","priority","urgency","evidence_status","provenance","created_at","expires_at","policy_id","policy_version","reason_code","schema_version","algorithm_version"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise OperationalNeedError("OperationalNeed fields are invalid")
        return cls(
            payload["need_id"], payload["source"], payload["target_ref"],
            OperationalMetricId(payload["metric_id"]), payload["current_value"],
            payload["desired_min"], payload["desired_max"], payload["unit"],
            payload["priority"], payload["urgency"], EvidenceStatus(payload["evidence_status"]),
            tuple(payload["provenance"]), datetime.fromisoformat(payload["created_at"]),
            datetime.fromisoformat(payload["expires_at"]), payload["policy_id"],
            payload["policy_version"], payload["reason_code"], payload["schema_version"],
            payload["algorithm_version"],
        )


@dataclass(frozen=True, slots=True)
class OperationalNeedDiagnostic:
    sample_id: str
    policy_id: str
    code: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "sample_id", _id(self.sample_id, "sample_id"))
        object.__setattr__(self, "policy_id", _id(self.policy_id, "policy_id"))
        object.__setattr__(self, "code", _id(self.code, "code"))

    def to_dict(self) -> dict[str, Any]:
        return {"sample_id": self.sample_id, "policy_id": self.policy_id, "code": self.code}

    @classmethod
    def from_dict(cls, payload: object) -> "OperationalNeedDiagnostic":
        if not isinstance(payload, Mapping) or set(payload) != {"sample_id","policy_id","code"}:
            raise OperationalNeedError("OperationalNeedDiagnostic fields are invalid")
        return cls(payload["sample_id"], payload["policy_id"], payload["code"])


@dataclass(frozen=True, slots=True)
class OperationalNeedRunResult:
    provider_id: str
    evaluated_at: datetime
    needs: tuple[OperationalNeed, ...]
    diagnostics: tuple[OperationalNeedDiagnostic, ...]
    schema_version: int = OPERATIONAL_NEED_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "provider_id", _id(self.provider_id, "provider_id"))
        object.__setattr__(self, "evaluated_at", _utc(self.evaluated_at, "evaluated_at"))
        needs = tuple(self.needs)
        diagnostics = tuple(self.diagnostics)
        if any(not isinstance(x, OperationalNeed) for x in needs) or len(needs) > MAX_OPERATIONAL_NEEDS:
            raise OperationalCapacityError("needs are invalid or exceed the bound")
        if any(not isinstance(x, OperationalNeedDiagnostic) for x in diagnostics):
            raise OperationalNeedError("diagnostics contain an invalid type")
        ids = [x.need_id for x in needs]
        if len(ids) != len(set(ids)):
            raise OperationalNeedError("need IDs must be unique")
        if isinstance(self.schema_version, bool) or self.schema_version != OPERATIONAL_NEED_SCHEMA_VERSION:
            raise OperationalCompatibilityError("unsupported run result schema")
        object.__setattr__(self, "needs", tuple(sorted(needs, key=lambda x: x.need_id)))
        object.__setattr__(self, "diagnostics", tuple(sorted(diagnostics, key=lambda x: (x.policy_id, x.sample_id, x.code))))

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider_id": self.provider_id, "evaluated_at": self.evaluated_at.isoformat(),
            "needs": [x.to_dict() for x in self.needs],
            "diagnostics": [x.to_dict() for x in self.diagnostics],
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "OperationalNeedRunResult":
        fields = {"provider_id","evaluated_at","needs","diagnostics","schema_version"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise OperationalNeedError("OperationalNeedRunResult fields are invalid")
        if not isinstance(payload["needs"], (tuple, list)) or not isinstance(payload["diagnostics"], (tuple, list)):
            raise OperationalNeedError("OperationalNeedRunResult needs/diagnostics must be arrays")
        return cls(
            payload["provider_id"], datetime.fromisoformat(payload["evaluated_at"]),
            tuple(OperationalNeed.from_dict(x) for x in payload["needs"]),
            tuple(OperationalNeedDiagnostic.from_dict(x) for x in payload["diagnostics"]),
            payload["schema_version"],
        )


def _need_identity_from_fields(
    *, source: str, target_ref: str, metric_id: OperationalMetricId,
    current_value: float | None, desired_min: float, desired_max: float,
    unit: str, priority: float, urgency: float, evidence_status: EvidenceStatus,
    provenance: tuple[str, ...], created_at: datetime, expires_at: datetime,
    policy_id: str, policy_version: str, reason_code: str,
    schema_version: int, algorithm_version: str,
) -> str:
    body = {
        "source": source, "target_ref": target_ref, "metric_id": metric_id.value,
        "current_value": current_value, "desired_min": desired_min,
        "desired_max": desired_max, "unit": unit, "priority": priority,
        "urgency": urgency, "evidence_status": evidence_status.value,
        "provenance": list(provenance), "created_at": created_at.isoformat(),
        "expires_at": expires_at.isoformat(), "policy_id": policy_id,
        "policy_version": policy_version, "reason_code": reason_code,
        "schema_version": schema_version, "algorithm_version": algorithm_version,
    }
    digest = sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:32]
    return f"operational-need:{digest}"


class OperationalNeedEngine:
    """Derive scheduler needs from registered typed metric samples and explicit policies."""

    def __init__(self, providers: OperationalMetricProviderRegistry) -> None:
        if not isinstance(providers, OperationalMetricProviderRegistry):
            raise TypeError("providers must be an OperationalMetricProviderRegistry")
        self._providers = providers

    def evaluate(
        self,
        snapshot: OperationalMetricSnapshot,
        policies: tuple[OperationalNeedPolicy, ...] | list[OperationalNeedPolicy],
        *,
        evaluated_at: datetime,
    ) -> OperationalNeedRunResult:
        if not isinstance(snapshot, OperationalMetricSnapshot):
            raise TypeError("snapshot must be OperationalMetricSnapshot")
        if not isinstance(policies, (tuple, list)):
            raise OperationalPolicyError("policies must be a tuple/list")
        if len(policies) > MAX_OPERATIONAL_POLICIES or any(not isinstance(x, OperationalNeedPolicy) for x in policies):
            raise OperationalCapacityError("policies are invalid or exceed the bound")
        ids = [x.policy_id for x in policies]
        if len(ids) != len(set(ids)):
            raise OperationalPolicyError("policy IDs must be unique within a run")
        now = _utc(evaluated_at, "evaluated_at")
        if snapshot.captured_at > now:
            raise OperationalMetricError("snapshot is future-dated")
        descriptor = self._providers.resolve(snapshot.provider_id)
        if descriptor is None:
            raise OperationalProviderError("snapshot provider is not explicitly registered")
        needs: list[OperationalNeed] = []
        diagnostics: list[OperationalNeedDiagnostic] = []
        ordered_policies = tuple(sorted(policies, key=lambda x: x.policy_id))
        for sample in snapshot.samples:
            self._providers.require(sample.provider_id, sample.metric_id)
            if sample.observed_at > now:
                raise OperationalMetricError("metric sample is future-dated")
            for policy in ordered_policies:
                if policy.metric_id is not sample.metric_id or policy.target_ref != sample.target_ref:
                    continue
                if now - sample.observed_at > timedelta(seconds=policy.stale_after_seconds):
                    diagnostics.append(OperationalNeedDiagnostic(sample.sample_id, policy.policy_id, "sample.stale"))
                    continue
                if sample.evidence_status is EvidenceStatus.UNKNOWN:
                    if not policy.emit_unknown:
                        diagnostics.append(OperationalNeedDiagnostic(sample.sample_id, policy.policy_id, "metric.unknown_suppressed"))
                        continue
                    reason = "metric.unknown"
                elif sample.evidence_status not in policy.allowed_evidence_statuses:
                    diagnostics.append(OperationalNeedDiagnostic(sample.sample_id, policy.policy_id, "evidence.not_permitted"))
                    continue
                elif sample.value < policy.desired_min:
                    reason = "metric.below_desired_range"
                elif sample.value > policy.desired_max:
                    reason = "metric.above_desired_range"
                else:
                    continue
                expires = now + timedelta(seconds=policy.ttl_seconds)
                need_id = _need_identity_from_fields(
                    source=snapshot.provider_id, target_ref=sample.target_ref,
                    metric_id=sample.metric_id, current_value=sample.value,
                    desired_min=policy.desired_min, desired_max=policy.desired_max,
                    unit=policy.unit, priority=policy.priority, urgency=policy.urgency,
                    evidence_status=sample.evidence_status, provenance=sample.provenance,
                    created_at=now, expires_at=expires, policy_id=policy.policy_id,
                    policy_version=policy.version, reason_code=reason,
                    schema_version=OPERATIONAL_NEED_SCHEMA_VERSION,
                    algorithm_version=OPERATIONAL_NEED_ALGORITHM_VERSION,
                )
                need = OperationalNeed(
                    need_id, snapshot.provider_id, sample.target_ref, sample.metric_id,
                    sample.value, policy.desired_min, policy.desired_max, policy.unit,
                    policy.priority, policy.urgency, sample.evidence_status,
                    sample.provenance, now, expires,
                    policy.policy_id, policy.version, reason,
                )
                needs.append(need)
                if len(needs) > MAX_OPERATIONAL_NEEDS:
                    raise OperationalCapacityError("operational need result exceeds the bound")
        return OperationalNeedRunResult(snapshot.provider_id, now, tuple(needs), tuple(diagnostics))
