"""Strict, versioned contracts for EFES event and appraisal data.

These contracts describe functional software state. They do not represent or
prove subjective emotional experience.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import json
import math
import re
from types import MappingProxyType
from typing import Any, Protocol, runtime_checkable
from uuid import uuid4


SCHEMA_VERSION = 1
MAX_EVENT_PAYLOAD_BYTES = 16_384
MAX_MODULATOR_CONTEXT_BYTES = 8_192
MAX_JSON_DEPTH = 8
_SAFE_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_DIMENSION_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


class EFESContractError(ValueError):
    """Raised when an EFES contract is invalid or a module violates its scope."""


class EvidenceStatus(str, Enum):
    """Epistemic status of a value; UNKNOWN is not equivalent to neutral."""

    OBSERVED = "observed"
    DERIVED = "derived"
    INFERRED = "inferred"
    UNKNOWN = "unknown"


def _identifier(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not _SAFE_IDENTIFIER.fullmatch(value):
        raise EFESContractError(
            f"{field_name} must be a safe identifier (ASCII letters, digits, dot, underscore, colon or hyphen)"
        )
    return value


def _aware_datetime(value: object, field_name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise EFESContractError(f"{field_name} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


def _finite_number(value: object, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EFESContractError(f"{field_name} must be a number, not a boolean")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise EFESContractError(f"{field_name} is outside the supported numeric range") from exc
    if not math.isfinite(result):
        raise EFESContractError(f"{field_name} must be finite")
    return result


def _plain_json(value: Any, *, depth: int = 0) -> Any:
    if depth > MAX_JSON_DEPTH:
        raise EFESContractError(f"JSON nesting exceeds maximum depth {MAX_JSON_DEPTH}")
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise EFESContractError("JSON numeric values must be finite")
        return value
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise EFESContractError("JSON object keys must be strings")
            result[key] = _plain_json(item, depth=depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [_plain_json(item, depth=depth + 1) for item in value]
    raise EFESContractError(f"Unsupported JSON value type: {type(value).__name__}")


def _freeze_json(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze_json(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_json(item) for item in value)
    return value


def _validated_json_mapping(
    value: object,
    *,
    field_name: str,
    max_bytes: int,
) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise EFESContractError(f"{field_name} must be a mapping")
    plain = _plain_json(value)
    if not isinstance(plain, dict):
        raise EFESContractError(f"{field_name} must be a JSON object")
    try:
        encoded = json.dumps(
            plain,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise EFESContractError(f"{field_name} is not valid JSON: {exc}") from exc
    if len(encoded) > max_bytes:
        raise EFESContractError(
            f"{field_name} is {len(encoded)} bytes; maximum is {max_bytes}"
        )
    return _freeze_json(plain)


def _thaw_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_json(item) for item in value]
    return value


def _tuple_of_identifiers(values: object, field_name: str) -> tuple[str, ...]:
    if not isinstance(values, (tuple, list)):
        raise EFESContractError(f"{field_name} must be a tuple or list")
    result = tuple(_identifier(item, field_name) for item in values)
    if len(result) != len(set(result)):
        raise EFESContractError(f"{field_name} must not contain duplicates")
    return result


def _require_identifier_sequence(values: object, field_name: str) -> tuple[str, ...]:
    if not isinstance(values, (tuple, list)):
        raise EFESContractError(f"{field_name} must be a JSON array")
    return tuple(values)


def _require_exact_fields(payload: object, expected: set[str], field_name: str) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping):
        raise EFESContractError(f"{field_name} must be a mapping")
    if any(not isinstance(key, str) for key in payload):
        raise EFESContractError(f"{field_name} keys must be strings")
    actual = set(payload)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise EFESContractError(
            f"{field_name} fields mismatch; missing={missing}, unexpected={extra}"
        )
    return payload


@dataclass(frozen=True, slots=True)
class EventProvenance:
    """Origin metadata for an event; it does not assert that the origin is truthful."""

    origin: str
    method: str
    evidence_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "origin", _identifier(self.origin, "origin"))
        object.__setattr__(self, "method", _identifier(self.method, "method"))
        object.__setattr__(
            self, "evidence_refs", _tuple_of_identifiers(self.evidence_refs, "evidence_refs")
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "origin": self.origin,
            "method": self.method,
            "evidence_refs": list(self.evidence_refs),
        }

    @classmethod
    def from_dict(cls, payload: object) -> "EventProvenance":
        data = _require_exact_fields(
            payload, {"origin", "method", "evidence_refs"}, "EventProvenance"
        )
        return cls(
            origin=data["origin"],
            method=data["method"],
            evidence_refs=_require_identifier_sequence(data["evidence_refs"], "evidence_refs"),
        )


@dataclass(frozen=True, slots=True)
class AffectiveEvent:
    """Validated, bounded event supplied to EFES by an authorized subsystem."""

    event_id: str
    event_type: str
    source: str
    occurred_at: datetime
    received_at: datetime
    payload: Mapping[str, Any]
    provenance: EventProvenance
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "event_id", _identifier(self.event_id, "event_id"))
        object.__setattr__(self, "event_type", _identifier(self.event_type, "event_type"))
        object.__setattr__(self, "source", _identifier(self.source, "source"))
        object.__setattr__(self, "occurred_at", _aware_datetime(self.occurred_at, "occurred_at"))
        object.__setattr__(self, "received_at", _aware_datetime(self.received_at, "received_at"))
        if (
            isinstance(self.schema_version, bool)
            or not isinstance(self.schema_version, int)
            or self.schema_version < 1
        ):
            raise EFESContractError("schema_version must be a positive integer")
        if not isinstance(self.provenance, EventProvenance):
            raise EFESContractError("provenance must be EventProvenance")
        object.__setattr__(
            self,
            "payload",
            _validated_json_mapping(
                self.payload,
                field_name="payload",
                max_bytes=MAX_EVENT_PAYLOAD_BYTES,
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type,
            "source": self.source,
            "occurred_at": self.occurred_at.isoformat(),
            "received_at": self.received_at.isoformat(),
            "payload": _thaw_json(self.payload),
            "provenance": self.provenance.to_dict(),
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "AffectiveEvent":
        data = _require_exact_fields(
            payload,
            {
                "event_id", "event_type", "source", "occurred_at", "received_at",
                "payload", "provenance", "schema_version",
            },
            "AffectiveEvent",
        )
        try:
            occurred_at = datetime.fromisoformat(data["occurred_at"])
            received_at = datetime.fromisoformat(data["received_at"])
        except (TypeError, ValueError) as exc:
            raise EFESContractError("event timestamps must be ISO-8601 strings") from exc
        return cls(
            event_id=data["event_id"],
            event_type=data["event_type"],
            source=data["source"],
            occurred_at=occurred_at,
            received_at=received_at,
            payload=data["payload"],
            provenance=EventProvenance.from_dict(data["provenance"]),
            schema_version=data["schema_version"],
        )


@dataclass(frozen=True, slots=True)
class NumericScale:
    """Declared range and optional unit for numeric appraisal dimensions."""

    minimum: float
    maximum: float
    unit: str = "normalized"

    def __post_init__(self) -> None:
        minimum = _finite_number(self.minimum, "scale.minimum")
        maximum = _finite_number(self.maximum, "scale.maximum")
        if minimum >= maximum:
            raise EFESContractError("scale.minimum must be less than scale.maximum")
        if not isinstance(self.unit, str) or not self.unit or len(self.unit) > 32:
            raise EFESContractError("scale.unit must be a non-empty string of at most 32 characters")
        object.__setattr__(self, "minimum", minimum)
        object.__setattr__(self, "maximum", maximum)

    def to_dict(self) -> dict[str, Any]:
        return {"minimum": self.minimum, "maximum": self.maximum, "unit": self.unit}

    @classmethod
    def from_dict(cls, payload: object) -> "NumericScale":
        data = _require_exact_fields(
            payload, {"minimum", "maximum", "unit"}, "NumericScale"
        )
        return cls(**data)


@dataclass(frozen=True, slots=True)
class AppraisalDimension:
    """One appraisal criterion with explicit value, confidence and provenance."""

    name: str
    value: Any
    status: EvidenceStatus
    confidence: float | None
    provenance: tuple[str, ...]
    scale: NumericScale | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not _DIMENSION_NAME.fullmatch(self.name):
            raise EFESContractError("dimension name must be a lowercase snake_case identifier")
        if not isinstance(self.status, EvidenceStatus):
            raise EFESContractError("status must be an EvidenceStatus")
        provenance = _tuple_of_identifiers(self.provenance, "provenance")
        object.__setattr__(self, "provenance", provenance)

        if self.confidence is not None:
            confidence = _finite_number(self.confidence, "confidence")
            if not 0.0 <= confidence <= 1.0:
                raise EFESContractError("confidence must be within [0, 1]")
            object.__setattr__(self, "confidence", confidence)

        if self.status is EvidenceStatus.UNKNOWN:
            if self.value is not None or self.confidence is not None:
                raise EFESContractError("UNKNOWN dimensions must have value=None and confidence=None")
            if self.scale is not None:
                raise EFESContractError("UNKNOWN dimensions cannot declare a numeric scale")
            return

        if self.value is None:
            raise EFESContractError("non-UNKNOWN dimensions require a value")
        if not provenance:
            raise EFESContractError("non-UNKNOWN dimensions require at least one provenance reference")
        plain_value = _plain_json(self.value)
        is_numeric = isinstance(plain_value, (int, float)) and not isinstance(plain_value, bool)
        if is_numeric:
            if self.scale is None or not isinstance(self.scale, NumericScale):
                raise EFESContractError("numeric dimensions require an explicit NumericScale")
            numeric = _finite_number(plain_value, "dimension.value")
            if not self.scale.minimum <= numeric <= self.scale.maximum:
                raise EFESContractError("numeric dimension value is outside its declared scale")
            object.__setattr__(self, "value", numeric)
        else:
            if self.scale is not None:
                raise EFESContractError("only numeric dimensions may declare NumericScale")
            # Store a recursively immutable JSON-compatible value.
            try:
                encoded = json.dumps(
                    plain_value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
                ).encode("utf-8")
            except (TypeError, ValueError, UnicodeError) as exc:
                raise EFESContractError(f"dimension value is not valid JSON: {exc}") from exc
            if len(encoded) > 4_096:
                raise EFESContractError("dimension value exceeds 4096 bytes")
            object.__setattr__(self, "value", _freeze_json(plain_value))

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value": _thaw_json(self.value),
            "status": self.status.value,
            "confidence": self.confidence,
            "provenance": list(self.provenance),
            "scale": self.scale.to_dict() if self.scale is not None else None,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "AppraisalDimension":
        data = _require_exact_fields(
            payload,
            {"name", "value", "status", "confidence", "provenance", "scale"},
            "AppraisalDimension",
        )
        try:
            status = EvidenceStatus(data["status"])
        except (TypeError, ValueError) as exc:
            raise EFESContractError("unsupported evidence status") from exc
        scale = NumericScale.from_dict(data["scale"]) if data["scale"] is not None else None
        return cls(
            name=data["name"],
            value=data["value"],
            status=status,
            confidence=data["confidence"],
            provenance=_require_identifier_sequence(data["provenance"], "provenance"),
            scale=scale,
        )


@dataclass(frozen=True, slots=True)
class AppraisalProfile:
    """Versioned collection of appraisal dimensions for one affective event."""

    event_id: str
    evaluator_id: str
    algorithm_version: str
    dimensions: Mapping[str, AppraisalDimension]
    profile_id: str = field(default_factory=lambda: f"profile:{uuid4()}")
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    parent_profile_id: str | None = None
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "event_id", _identifier(self.event_id, "event_id"))
        object.__setattr__(self, "evaluator_id", _identifier(self.evaluator_id, "evaluator_id"))
        object.__setattr__(
            self, "algorithm_version", _identifier(self.algorithm_version, "algorithm_version")
        )
        object.__setattr__(self, "profile_id", _identifier(self.profile_id, "profile_id"))
        if self.parent_profile_id is not None:
            object.__setattr__(
                self, "parent_profile_id", _identifier(self.parent_profile_id, "parent_profile_id")
            )
        object.__setattr__(self, "created_at", _aware_datetime(self.created_at, "created_at"))
        if (
            isinstance(self.schema_version, bool)
            or not isinstance(self.schema_version, int)
            or self.schema_version < 1
        ):
            raise EFESContractError("schema_version must be a positive integer")
        if not isinstance(self.dimensions, Mapping) or not self.dimensions:
            raise EFESContractError("dimensions must be a non-empty mapping")
        copied: dict[str, AppraisalDimension] = {}
        for key, dimension in self.dimensions.items():
            if not isinstance(key, str) or not _DIMENSION_NAME.fullmatch(key):
                raise EFESContractError("dimension mapping keys must be lowercase snake_case")
            if not isinstance(dimension, AppraisalDimension):
                raise EFESContractError("all dimensions must be AppraisalDimension objects")
            if key != dimension.name:
                raise EFESContractError("dimension mapping key must match dimension.name")
            copied[key] = dimension
        object.__setattr__(self, "dimensions", MappingProxyType(copied))

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "evaluator_id": self.evaluator_id,
            "algorithm_version": self.algorithm_version,
            "dimensions": {key: value.to_dict() for key, value in self.dimensions.items()},
            "profile_id": self.profile_id,
            "created_at": self.created_at.isoformat(),
            "parent_profile_id": self.parent_profile_id,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "AppraisalProfile":
        data = _require_exact_fields(
            payload,
            {
                "event_id", "evaluator_id", "algorithm_version", "dimensions",
                "profile_id", "created_at", "parent_profile_id", "schema_version",
            },
            "AppraisalProfile",
        )
        if not isinstance(data["dimensions"], Mapping):
            raise EFESContractError("dimensions must be a mapping")
        try:
            created_at = datetime.fromisoformat(data["created_at"])
        except (TypeError, ValueError) as exc:
            raise EFESContractError("created_at must be an ISO-8601 string") from exc
        return cls(
            event_id=data["event_id"],
            evaluator_id=data["evaluator_id"],
            algorithm_version=data["algorithm_version"],
            dimensions={
                key: AppraisalDimension.from_dict(value)
                for key, value in data["dimensions"].items()
            },
            profile_id=data["profile_id"],
            created_at=created_at,
            parent_profile_id=data["parent_profile_id"],
            schema_version=data["schema_version"],
        )


@dataclass(frozen=True, slots=True)
class ModulatorSpec:
    """Declarative scope for a factor that modifies appraisal dimensions."""

    modulator_id: str
    version: str
    input_keys: tuple[str, ...]
    target_dimensions: tuple[str, ...]
    algorithm_version: str
    enabled_by_default: bool = False
    schema_version: int = SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "modulator_id", _identifier(self.modulator_id, "modulator_id"))
        object.__setattr__(self, "version", _identifier(self.version, "version"))
        object.__setattr__(
            self, "algorithm_version", _identifier(self.algorithm_version, "algorithm_version")
        )
        object.__setattr__(self, "input_keys", _tuple_of_identifiers(self.input_keys, "input_keys"))
        targets = _tuple_of_identifiers(self.target_dimensions, "target_dimensions")
        if not targets:
            raise EFESContractError("target_dimensions must not be empty")
        for name in targets:
            if not _DIMENSION_NAME.fullmatch(name):
                raise EFESContractError("target_dimensions must contain dimension names")
        object.__setattr__(self, "target_dimensions", targets)
        if not isinstance(self.enabled_by_default, bool):
            raise EFESContractError("enabled_by_default must be boolean")
        if (
            isinstance(self.schema_version, bool)
            or not isinstance(self.schema_version, int)
            or self.schema_version < 1
        ):
            raise EFESContractError("schema_version must be a positive integer")


@runtime_checkable
class Modulator(Protocol):
    """Trusted, reviewed implementation of one declared appraisal modifier.

    Implementations must be deterministic for identical inputs unless their
    manifest and tests explicitly document otherwise. The protocol does not
    sandbox Python code or prevent side effects at the operating-system level.
    """

    @property
    def spec(self) -> ModulatorSpec:
        ...

    def apply(
        self,
        profile: AppraisalProfile,
        context: Mapping[str, Any],
    ) -> AppraisalProfile:
        ...


def apply_modulator(
    modulator: Modulator,
    profile: AppraisalProfile,
    context: Mapping[str, Any],
) -> AppraisalProfile:
    """Apply one modulator and enforce its declared data and dimension scope.

    This validates the returned profile; it is not an OS sandbox. The caller
    must only register reviewed implementations and keep Host authority separate.
    """
    if not isinstance(profile, AppraisalProfile):
        raise TypeError("profile must be an AppraisalProfile")
    if not isinstance(modulator, Modulator):
        raise TypeError("modulator must implement the Modulator protocol")
    spec = modulator.spec
    if not isinstance(spec, ModulatorSpec):
        raise EFESContractError("modulator.spec must be a ModulatorSpec")

    safe_context = _validated_json_mapping(
        context,
        field_name="modulator context",
        max_bytes=MAX_MODULATOR_CONTEXT_BYTES,
    )
    unexpected = set(safe_context) - set(spec.input_keys)
    if unexpected:
        raise EFESContractError(
            f"modulator received undeclared context keys: {', '.join(sorted(unexpected))}"
        )

    result = modulator.apply(profile, safe_context)
    if not isinstance(result, AppraisalProfile):
        raise EFESContractError("modulator must return an AppraisalProfile")
    if result.event_id != profile.event_id:
        raise EFESContractError("modulator cannot change event_id")
    if result.evaluator_id != profile.evaluator_id:
        raise EFESContractError("modulator cannot change evaluator_id")
    if result.algorithm_version != profile.algorithm_version:
        raise EFESContractError("modulator cannot change appraisal algorithm_version")
    if result.schema_version != profile.schema_version:
        raise EFESContractError("modulator cannot change profile schema_version")
    if result.profile_id == profile.profile_id or result.parent_profile_id != profile.profile_id:
        raise EFESContractError("modulator output must be a new profile linked to its parent")
    if result.created_at < profile.created_at:
        raise EFESContractError("modulator output cannot move profile time backwards")
    if not set(profile.dimensions).issubset(result.dimensions):
        raise EFESContractError("modulator cannot remove existing dimensions")

    changed = {
        name
        for name in set(profile.dimensions) | set(result.dimensions)
        if profile.dimensions.get(name) != result.dimensions.get(name)
    }
    unauthorized = changed - set(spec.target_dimensions)
    if unauthorized:
        raise EFESContractError(
            f"modulator changed undeclared dimensions: {', '.join(sorted(unauthorized))}"
        )
    source_ref = f"modulator:{spec.modulator_id}"
    for name in changed:
        if source_ref not in result.dimensions[name].provenance:
            raise EFESContractError(
                f"modulator-changed dimension '{name}' must record provenance '{source_ref}'"
            )
    return result
