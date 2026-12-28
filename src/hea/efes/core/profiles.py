"""Versioned, declarative EFES emotion-profile contracts.

This module defines immutable data contracts and validators only. It does not
evaluate profiles, infer emotions, execute configured expressions, or model
subjective experience. Deterministic matching is implemented separately in
profile_engine.py.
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
from typing import Any

from .contracts import (
    EFESContractError,
    EvidenceStatus,
    EventProvenance,
    NumericScale,
)


PROFILE_SCHEMA_VERSION = 1
PROFILE_CONTRACTS_ALGORITHM_VERSION = "profile-contracts-v1"
MAX_PROFILE_CONDITIONS = 64
MAX_PROFILE_DIMENSIONS = 64
MAX_PROFILE_CATALOG_SIZE = 256
MAX_PROFILE_DESCRIPTION_CHARS = 1_024
MAX_PROFILE_NAME_CHARS = 128
MAX_PROFILE_JSON_BYTES = 4_096
MAX_PROFILE_MATCH_DIAGNOSTICS = 32
MAX_PROFILE_SOURCE_REFS = 128
MAX_IN_CONDITION_VALUES = 32

_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_DIMENSION_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


class ProfileContractError(EFESContractError):
    """Raised when an Emotion Profile or ProfileMatch contract is invalid."""


class ConditionOperator(str, Enum):
    """Declarative operators; no Python expression or executable predicate."""

    EQUALS = "equals"
    NOT_EQUALS = "not_equals"
    GREATER_THAN = "greater_than"
    GREATER_OR_EQUAL = "greater_or_equal"
    LESS_THAN = "less_than"
    LESS_OR_EQUAL = "less_or_equal"
    IN = "in"


ProfileConditionOperator = ConditionOperator


class ConditionResultStatus(str, Enum):
    """Outcome of evaluating one declarative profile condition."""

    SATISFIED = "satisfied"
    NOT_SATISFIED = "not_satisfied"
    INDETERMINATE = "indeterminate"


class ProfileMatchStatus(str, Enum):
    """Aggregate status; multiple profiles may match the same appraisal."""

    MATCH = "match"
    NO_MATCH = "no_match"
    INDETERMINATE = "indeterminate"


def _identifier(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise ProfileContractError(f"{field_name} must be a safe identifier")
    return value


def _dimension_name(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not _DIMENSION_NAME.fullmatch(value):
        raise ProfileContractError(
            f"{field_name} must be a lowercase snake_case dimension name"
        )
    return value


def _text(value: object, field_name: str, maximum: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ProfileContractError(
            f"{field_name} must be non-empty text of at most {maximum} characters"
        )
    if value != value.strip():
        raise ProfileContractError(f"{field_name} must not contain outer whitespace")
    return value


def _boolean(value: object, field_name: str) -> bool:
    if not isinstance(value, bool):
        raise ProfileContractError(f"{field_name} must be a boolean")
    return value


def _positive_integer(value: object, field_name: str, *, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
        raise ProfileContractError(
            f"{field_name} must be an integer within [1, {maximum}]"
        )
    return value


def _aware_datetime(value: object, field_name: str) -> datetime:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        raise ProfileContractError(
            f"{field_name} must be a timezone-aware datetime"
        )
    return value.astimezone(timezone.utc)


def _finite_number(value: object, field_name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProfileContractError(f"{field_name} must be a number, not a boolean")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise ProfileContractError(
            f"{field_name} is outside the supported numeric range"
        ) from exc
    if not math.isfinite(result):
        raise ProfileContractError(f"{field_name} must be finite")
    return result


def _plain_json(value: Any, *, depth: int = 0) -> Any:
    if depth > 8:
        raise ProfileContractError("JSON nesting exceeds maximum depth 8")
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ProfileContractError("JSON numeric values must be finite")
        return value
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ProfileContractError("JSON object keys must be strings")
            result[key] = _plain_json(item, depth=depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [_plain_json(item, depth=depth + 1) for item in value]
    raise ProfileContractError(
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


def _bounded_json(value: object, field_name: str, *, max_bytes: int = MAX_PROFILE_JSON_BYTES) -> Any:
    plain = _plain_json(value)
    try:
        encoded = json.dumps(
            plain,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError, UnicodeError) as exc:
        raise ProfileContractError(f"{field_name} is not valid UTF-8 JSON") from exc
    if len(encoded) > max_bytes:
        raise ProfileContractError(
            f"{field_name} exceeds the {max_bytes}-byte limit"
        )
    return _freeze_json(plain)


def _string_sequence(
    values: object,
    field_name: str,
    *,
    dimension_names: bool = False,
    maximum: int = MAX_PROFILE_DIMENSIONS,
    allow_empty: bool = False,
) -> tuple[str, ...]:
    if not isinstance(values, (tuple, list)):
        raise ProfileContractError(f"{field_name} must be a tuple or list")
    if len(values) > maximum:
        raise ProfileContractError(f"{field_name} exceeds {maximum} entries")
    validator = _dimension_name if dimension_names else _identifier
    result = tuple(validator(item, field_name) for item in values)
    if not allow_empty and not result:
        raise ProfileContractError(f"{field_name} must not be empty")
    if len(result) != len(set(result)):
        raise ProfileContractError(f"{field_name} must not contain duplicates")
    return result


def _exact_fields(
    payload: object, expected: set[str], field_name: str
) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping):
        raise ProfileContractError(f"{field_name} must be a mapping")
    if any(not isinstance(key, str) for key in payload):
        raise ProfileContractError(f"{field_name} keys must be strings")
    actual = set(payload)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise ProfileContractError(
            f"{field_name} fields mismatch; missing={missing}, unexpected={extra}"
        )
    return payload


def _parse_timestamp(value: object, field_name: str) -> datetime:
    if not isinstance(value, str):
        raise ProfileContractError(f"{field_name} must be an ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ProfileContractError(
            f"{field_name} must be an ISO-8601 string"
        ) from exc
    return _aware_datetime(parsed, field_name)


@dataclass(frozen=True, slots=True)
class ProfileCondition:
    """One data-only condition over a named appraisal dimension.

    Numeric operators require a declared NumericScale. EQUALS/NOT_EQUALS also
    accept bounded JSON values, allowing structured dimensions to be compared
    without executable expressions. IN is restricted to scalar candidates.
    """

    condition_id: str
    dimension: str
    operator: ConditionOperator
    expected: Any
    required: bool = True
    scale: NumericScale | None = None

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "condition_id", _identifier(self.condition_id, "condition_id")
        )
        object.__setattr__(
            self, "dimension", _dimension_name(self.dimension, "dimension")
        )
        if not isinstance(self.operator, ConditionOperator):
            raise ProfileContractError("operator must be a ConditionOperator")
        _boolean(self.required, "required")

        plain = _plain_json(self.expected)
        if plain is None:
            raise ProfileContractError(
                "expected must not be null; UNKNOWN is represented by evidence status"
            )

        numeric_operators = {
            ConditionOperator.GREATER_THAN,
            ConditionOperator.GREATER_OR_EQUAL,
            ConditionOperator.LESS_THAN,
            ConditionOperator.LESS_OR_EQUAL,
        }

        if self.operator in numeric_operators:
            if isinstance(plain, bool) or not isinstance(plain, (int, float)):
                raise ProfileContractError(
                    f"{self.operator.value} requires a numeric expected value"
                )
            self._validate_numeric(plain, self.scale)
            return

        if self.operator is ConditionOperator.IN:
            if not isinstance(plain, list) or not 1 <= len(plain) <= MAX_IN_CONDITION_VALUES:
                raise ProfileContractError(
                    f"IN expects 1 to {MAX_IN_CONDITION_VALUES} scalar candidates"
                )
            if any(
                item is None or isinstance(item, (dict, list))
                for item in plain
            ):
                raise ProfileContractError("IN candidates must be non-null scalars")
            kinds = {
                "number" if isinstance(item, (int, float)) and not isinstance(item, bool)
                else type(item).__name__
                for item in plain
            }
            if len(kinds) != 1:
                raise ProfileContractError("IN candidates must have one consistent type")
            if kinds == {"number"}:
                for item in plain:
                    self._validate_numeric(item, self.scale)
            elif self.scale is not None:
                raise ProfileContractError(
                    "scale is only valid for numeric condition values"
                )
            frozen = tuple(
                _finite_number(item, "expected candidate")
                if isinstance(item, (int, float)) and not isinstance(item, bool)
                else item
                for item in plain
            )
            try:
                encoded = json.dumps(
                    list(frozen), ensure_ascii=False, separators=(",", ":"), allow_nan=False
                ).encode("utf-8")
            except (TypeError, ValueError, UnicodeError) as exc:
                raise ProfileContractError("IN candidates are not valid UTF-8 JSON") from exc
            if len(encoded) > MAX_PROFILE_JSON_BYTES:
                raise ProfileContractError("IN candidates exceed the JSON size limit")
            object.__setattr__(self, "expected", frozen)
            return

        is_numeric = isinstance(plain, (int, float)) and not isinstance(plain, bool)
        if is_numeric:
            self._validate_numeric(plain, self.scale)
            object.__setattr__(self, "expected", _finite_number(plain, "expected"))
        else:
            if self.scale is not None:
                raise ProfileContractError(
                    "scale is only valid for numeric condition values"
                )
            if self.operator not in {
                ConditionOperator.EQUALS,
                ConditionOperator.NOT_EQUALS,
            }:
                raise ProfileContractError(
                    "structured values support only EQUALS and NOT_EQUALS"
                )
            object.__setattr__(
                self,
                "expected",
                _bounded_json(plain, "expected"),
            )

    @staticmethod
    def _validate_numeric(value: object, scale: NumericScale | None) -> float:
        if not isinstance(scale, NumericScale):
            raise ProfileContractError("numeric conditions require a NumericScale")
        number = _finite_number(value, "expected")
        if not scale.minimum <= number <= scale.maximum:
            raise ProfileContractError(
                "expected value is outside its declared NumericScale"
            )
        return number

    def to_dict(self) -> dict[str, Any]:
        return {
            "condition_id": self.condition_id,
            "dimension": self.dimension,
            "operator": self.operator.value,
            "expected": _thaw_json(self.expected),
            "required": self.required,
            "scale": self.scale.to_dict() if self.scale is not None else None,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "ProfileCondition":
        data = _exact_fields(
            payload,
            {
                "condition_id",
                "dimension",
                "operator",
                "expected",
                "required",
                "scale",
            },
            "ProfileCondition",
        )
        try:
            operator = ConditionOperator(data["operator"])
        except (TypeError, ValueError) as exc:
            raise ProfileContractError("unsupported condition operator") from exc
        scale = (
            NumericScale.from_dict(data["scale"])
            if data["scale"] is not None
            else None
        )
        return cls(
            condition_id=data["condition_id"],
            dimension=data["dimension"],
            operator=operator,
            expected=data["expected"],
            required=data["required"],
            scale=scale,
        )


@dataclass(frozen=True, slots=True)
class EvidencePolicy:
    """Evidence acceptance rules for a profile; not a confidence calibration."""

    allowed_statuses: tuple[EvidenceStatus, ...] = (
        EvidenceStatus.OBSERVED,
        EvidenceStatus.DERIVED,
    )
    minimum_provenance_refs: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.allowed_statuses, (tuple, list)):
            raise ProfileContractError("allowed_statuses must be a tuple or list")
        statuses = tuple(self.allowed_statuses)
        if not statuses or len(statuses) != len(set(statuses)):
            raise ProfileContractError(
                "allowed_statuses must be non-empty and contain no duplicates"
            )
        if any(
            not isinstance(item, EvidenceStatus) or item is EvidenceStatus.UNKNOWN
            for item in statuses
        ):
            raise ProfileContractError(
                "allowed_statuses must contain OBSERVED, DERIVED or INFERRED only"
            )
        object.__setattr__(self, "allowed_statuses", statuses)
        if (
            isinstance(self.minimum_provenance_refs, bool)
            or not isinstance(self.minimum_provenance_refs, int)
            or not 1 <= self.minimum_provenance_refs <= MAX_PROFILE_SOURCE_REFS
        ):
            raise ProfileContractError(
                f"minimum_provenance_refs must be within [1, {MAX_PROFILE_SOURCE_REFS}]"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed_statuses": [item.value for item in self.allowed_statuses],
            "minimum_provenance_refs": self.minimum_provenance_refs,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "EvidencePolicy":
        data = _exact_fields(
            payload,
            {"allowed_statuses", "minimum_provenance_refs"},
            "EvidencePolicy",
        )
        if not isinstance(data["allowed_statuses"], (list, tuple)):
            raise ProfileContractError("allowed_statuses must be a JSON array")
        try:
            statuses = tuple(EvidenceStatus(item) for item in data["allowed_statuses"])
        except (TypeError, ValueError) as exc:
            raise ProfileContractError("unsupported evidence status") from exc
        return cls(
            allowed_statuses=statuses,
            minimum_provenance_refs=data["minimum_provenance_refs"],
        )


@dataclass(frozen=True, slots=True)
class ProfileDefinition:
    """Immutable, versioned definition of a descriptive appraisal pattern."""

    profile_id: str
    name: str
    version: str
    description: str
    required_dimensions: tuple[str, ...]
    conditions: tuple[ProfileCondition, ...]
    valid_event_types: tuple[str, ...]
    component_template: Mapping[str, Any]
    created_by: str
    optional_dimensions: tuple[str, ...] = ()
    evidence_policy: EvidencePolicy = field(default_factory=EvidencePolicy)
    enabled: bool = True
    reviewed_by: str | None = None
    foundation_refs: tuple[str, ...] = ()
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    schema_version: int = PROFILE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "profile_id", _identifier(self.profile_id, "profile_id"))
        object.__setattr__(self, "version", _identifier(self.version, "version"))
        object.__setattr__(
            self, "name", _text(self.name, "name", MAX_PROFILE_NAME_CHARS)
        )
        object.__setattr__(
            self,
            "description",
            _text(self.description, "description", MAX_PROFILE_DESCRIPTION_CHARS),
        )
        object.__setattr__(self, "created_by", _identifier(self.created_by, "created_by"))
        if self.reviewed_by is not None:
            object.__setattr__(
                self, "reviewed_by", _identifier(self.reviewed_by, "reviewed_by")
            )
        object.__setattr__(self, "created_at", _aware_datetime(self.created_at, "created_at"))

        required = _string_sequence(
            self.required_dimensions, "required_dimensions", dimension_names=True
        )
        optional = _string_sequence(
            self.optional_dimensions,
            "optional_dimensions",
            dimension_names=True,
            allow_empty=True,
        )
        if set(required) & set(optional):
            raise ProfileContractError(
                "required_dimensions and optional_dimensions must be disjoint"
            )
        if len(required) + len(optional) > MAX_PROFILE_DIMENSIONS:
            raise ProfileContractError(
                f"profile exceeds {MAX_PROFILE_DIMENSIONS} dimensions"
            )
        object.__setattr__(self, "required_dimensions", required)
        object.__setattr__(self, "optional_dimensions", optional)

        if not isinstance(self.conditions, (tuple, list)) or not self.conditions:
            raise ProfileContractError("conditions must be a non-empty tuple or list")
        conditions = tuple(self.conditions)
        if len(conditions) > MAX_PROFILE_CONDITIONS:
            raise ProfileContractError(
                f"conditions exceeds {MAX_PROFILE_CONDITIONS} entries"
            )
        if any(not isinstance(item, ProfileCondition) for item in conditions):
            raise ProfileContractError(
                "conditions must contain ProfileCondition objects"
            )
        condition_ids = tuple(item.condition_id for item in conditions)
        if len(condition_ids) != len(set(condition_ids)):
            raise ProfileContractError("condition_id values must be unique")
        allowed_dimensions = set(required) | set(optional)
        for condition in conditions:
            if condition.dimension not in allowed_dimensions:
                raise ProfileContractError(
                    f"condition {condition.condition_id} references an undeclared dimension"
                )
            if condition.required and condition.dimension not in required:
                raise ProfileContractError(
                    "required conditions must target required_dimensions"
                )
            if not condition.required and condition.dimension not in optional:
                raise ProfileContractError(
                    "optional conditions must target optional_dimensions"
                )
        required_condition_dimensions = {
            item.dimension for item in conditions if item.required
        }
        if required_condition_dimensions != set(required):
            raise ProfileContractError(
                "every required dimension must have at least one required condition"
            )
        object.__setattr__(self, "conditions", conditions)

        event_types = _string_sequence(
            self.valid_event_types,
            "valid_event_types",
            maximum=MAX_PROFILE_DIMENSIONS,
        )
        object.__setattr__(self, "valid_event_types", event_types)

        if not isinstance(self.component_template, Mapping) or not self.component_template:
            raise ProfileContractError("component_template must be a non-empty mapping")
        template = _bounded_json(
            self.component_template, "component_template", max_bytes=MAX_PROFILE_JSON_BYTES
        )
        if not isinstance(template, Mapping):
            raise ProfileContractError("component_template must be a JSON object")
        for key in template:
            _identifier(key, "component_template key")
        object.__setattr__(self, "component_template", template)

        if not isinstance(self.evidence_policy, EvidencePolicy):
            raise ProfileContractError("evidence_policy must be an EvidencePolicy")
        _boolean(self.enabled, "enabled")
        refs = _string_sequence(
            self.foundation_refs,
            "foundation_refs",
            maximum=MAX_PROFILE_SOURCE_REFS,
            allow_empty=True,
        )
        object.__setattr__(self, "foundation_refs", refs)

        if (
            isinstance(self.schema_version, bool)
            or not isinstance(self.schema_version, int)
            or self.schema_version != PROFILE_SCHEMA_VERSION
        ):
            raise ProfileContractError(
                f"unsupported ProfileDefinition schema_version: {self.schema_version!r}"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "required_dimensions": list(self.required_dimensions),
            "optional_dimensions": list(self.optional_dimensions),
            "conditions": [item.to_dict() for item in self.conditions],
            "valid_event_types": list(self.valid_event_types),
            "component_template": _thaw_json(self.component_template),
            "evidence_policy": self.evidence_policy.to_dict(),
            "enabled": self.enabled,
            "created_by": self.created_by,
            "reviewed_by": self.reviewed_by,
            "foundation_refs": list(self.foundation_refs),
            "created_at": self.created_at.isoformat(),
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "ProfileDefinition":
        data = _exact_fields(
            payload,
            {
                "profile_id",
                "name",
                "version",
                "description",
                "required_dimensions",
                "optional_dimensions",
                "conditions",
                "valid_event_types",
                "component_template",
                "evidence_policy",
                "enabled",
                "created_by",
                "reviewed_by",
                "foundation_refs",
                "created_at",
                "schema_version",
            },
            "ProfileDefinition",
        )
        if not isinstance(data["conditions"], (list, tuple)):
            raise ProfileContractError("conditions must be a JSON array")
        return cls(
            profile_id=data["profile_id"],
            name=data["name"],
            version=data["version"],
            description=data["description"],
            required_dimensions=_string_sequence(
                data["required_dimensions"],
                "required_dimensions",
                dimension_names=True,
            ),
            optional_dimensions=_string_sequence(
                data["optional_dimensions"],
                "optional_dimensions",
                dimension_names=True,
                allow_empty=True,
            ),
            conditions=tuple(
                ProfileCondition.from_dict(item) for item in data["conditions"]
            ),
            valid_event_types=_string_sequence(
                data["valid_event_types"], "valid_event_types"
            ),
            component_template=data["component_template"],
            evidence_policy=EvidencePolicy.from_dict(data["evidence_policy"]),
            enabled=data["enabled"],
            created_by=data["created_by"],
            reviewed_by=data["reviewed_by"],
            foundation_refs=_string_sequence(
                data["foundation_refs"],
                "foundation_refs",
                maximum=MAX_PROFILE_SOURCE_REFS,
                allow_empty=True,
            ),
            created_at=_parse_timestamp(data["created_at"], "created_at"),
            schema_version=data["schema_version"],
        )


# Domain-language alias: both names refer to the same immutable contract.
EmotionProfile = ProfileDefinition


@dataclass(frozen=True, slots=True)
class ConditionEvaluation:
    """Sanitized outcome for one condition; raw appraisal values are not copied."""

    condition_id: str
    dimension: str
    result: ConditionResultStatus
    evidence_status: EvidenceStatus
    required: bool
    source_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "condition_id", _identifier(self.condition_id, "condition_id")
        )
        object.__setattr__(
            self, "dimension", _dimension_name(self.dimension, "dimension")
        )
        if not isinstance(self.result, ConditionResultStatus):
            raise ProfileContractError("result must be a ConditionResultStatus")
        if not isinstance(self.evidence_status, EvidenceStatus):
            raise ProfileContractError("evidence_status must be an EvidenceStatus")
        _boolean(self.required, "required")
        refs = _string_sequence(
            self.source_refs,
            "source_refs",
            maximum=MAX_PROFILE_SOURCE_REFS,
            allow_empty=True,
        )
        object.__setattr__(self, "source_refs", refs)
        if self.result is ConditionResultStatus.INDETERMINATE:
            if self.evidence_status is not EvidenceStatus.UNKNOWN:
                raise ProfileContractError(
                    "INDETERMINATE condition results must use UNKNOWN evidence status"
                )
        else:
            if self.evidence_status is EvidenceStatus.UNKNOWN:
                raise ProfileContractError(
                    "determinate condition results cannot use UNKNOWN evidence status"
                )
            if not refs:
                raise ProfileContractError(
                    "determinate condition results require source_refs"
                )

    def to_dict(self) -> dict[str, Any]:
        return {
            "condition_id": self.condition_id,
            "dimension": self.dimension,
            "result": self.result.value,
            "evidence_status": self.evidence_status.value,
            "required": self.required,
            "source_refs": list(self.source_refs),
        }

    @classmethod
    def from_dict(cls, payload: object) -> "ConditionEvaluation":
        data = _exact_fields(
            payload,
            {
                "condition_id",
                "dimension",
                "result",
                "evidence_status",
                "required",
                "source_refs",
            },
            "ConditionEvaluation",
        )
        try:
            result = ConditionResultStatus(data["result"])
            evidence_status = EvidenceStatus(data["evidence_status"])
        except (TypeError, ValueError) as exc:
            raise ProfileContractError("unsupported condition/evidence status") from exc
        return cls(
            condition_id=data["condition_id"],
            dimension=data["dimension"],
            result=result,
            evidence_status=evidence_status,
            required=data["required"],
            source_refs=_string_sequence(
                data["source_refs"],
                "source_refs",
                maximum=MAX_PROFILE_SOURCE_REFS,
                allow_empty=True,
            ),
        )


_EVIDENCE_RANK = {
    EvidenceStatus.OBSERVED: 0,
    EvidenceStatus.DERIVED: 1,
    EvidenceStatus.INFERRED: 2,
    EvidenceStatus.UNKNOWN: 3,
}


@dataclass(frozen=True, slots=True)
class ProfileMatch:
    """Versioned result contract; no evaluator or matching behavior is included."""

    match_id: str
    profile_id: str
    profile_version: str
    event_id: str
    appraisal_profile_id: str
    evaluated_at: datetime
    required_dimensions: tuple[str, ...]
    optional_dimensions: tuple[str, ...]
    unknown_required_dimensions: tuple[str, ...]
    condition_results: tuple[ConditionEvaluation, ...]
    coverage: float
    match_status: ProfileMatchStatus
    evidence_status: EvidenceStatus
    source_refs: tuple[str, ...]
    provenance: EventProvenance
    correlation_id: str
    algorithm_id: str = "efes.profile.match"
    algorithm_version: str = PROFILE_CONTRACTS_ALGORITHM_VERSION
    producer: str = "efes.profile"
    confidence: float | None = None
    diagnostics: tuple[str, ...] = ()
    schema_version: int = PROFILE_SCHEMA_VERSION

    def __post_init__(self) -> None:
        for name in (
            "match_id",
            "profile_id",
            "profile_version",
            "event_id",
            "appraisal_profile_id",
            "algorithm_id",
            "algorithm_version",
            "producer",
            "correlation_id",
        ):
            object.__setattr__(self, name, _identifier(getattr(self, name), name))
        object.__setattr__(
            self, "evaluated_at", _aware_datetime(self.evaluated_at, "evaluated_at")
        )
        required = _string_sequence(
            self.required_dimensions, "required_dimensions", dimension_names=True
        )
        optional = _string_sequence(
            self.optional_dimensions,
            "optional_dimensions",
            dimension_names=True,
            allow_empty=True,
        )
        if set(required) & set(optional):
            raise ProfileContractError(
                "required_dimensions and optional_dimensions must be disjoint"
            )
        unknown = _string_sequence(
            self.unknown_required_dimensions,
            "unknown_required_dimensions",
            dimension_names=True,
            allow_empty=True,
        )
        if not set(unknown).issubset(required):
            raise ProfileContractError(
                "unknown_required_dimensions must be a subset of required_dimensions"
            )
        object.__setattr__(self, "required_dimensions", required)
        object.__setattr__(self, "optional_dimensions", optional)
        object.__setattr__(self, "unknown_required_dimensions", unknown)

        if not isinstance(self.condition_results, (tuple, list)) or not self.condition_results:
            raise ProfileContractError(
                "condition_results must be a non-empty tuple or list"
            )
        evaluations = tuple(self.condition_results)
        if len(evaluations) > MAX_PROFILE_CONDITIONS:
            raise ProfileContractError(
                f"condition_results exceeds {MAX_PROFILE_CONDITIONS} entries"
            )
        if any(not isinstance(item, ConditionEvaluation) for item in evaluations):
            raise ProfileContractError(
                "condition_results must contain ConditionEvaluation objects"
            )
        condition_ids = tuple(item.condition_id for item in evaluations)
        if len(condition_ids) != len(set(condition_ids)):
            raise ProfileContractError("condition_results must have unique condition_id values")
        allowed_dimensions = set(required) | set(optional)
        for item in evaluations:
            if item.dimension not in allowed_dimensions:
                raise ProfileContractError(
                    "condition result references an undeclared dimension"
                )
            if item.required and item.dimension not in required:
                raise ProfileContractError(
                    "required condition result must target a required dimension"
                )
            if not item.required and item.dimension not in optional:
                raise ProfileContractError(
                    "optional condition result must target an optional dimension"
                )
        required_result_dimensions = {
            item.dimension for item in evaluations if item.required
        }
        if required_result_dimensions != set(required):
            raise ProfileContractError(
                "condition_results must cover every required dimension"
            )
        unknown_from_results = {
            item.dimension
            for item in evaluations
            if item.required
            and item.result is ConditionResultStatus.INDETERMINATE
        }
        if unknown_from_results != set(unknown):
            raise ProfileContractError(
                "unknown_required_dimensions must match indeterminate required dimensions"
            )
        object.__setattr__(self, "condition_results", evaluations)

        coverage = _finite_number(self.coverage, "coverage")
        expected_coverage = (
            len(required) - len(unknown)
        ) / len(required)
        if not 0.0 <= coverage <= 1.0 or not math.isclose(
            coverage, expected_coverage, rel_tol=0.0, abs_tol=1e-9
        ):
            raise ProfileContractError(
                "coverage must equal the known-required-dimension fraction"
            )
        object.__setattr__(self, "coverage", coverage)

        if not isinstance(self.match_status, ProfileMatchStatus):
            raise ProfileContractError("match_status must be a ProfileMatchStatus")
        if not isinstance(self.evidence_status, EvidenceStatus):
            raise ProfileContractError("evidence_status must be an EvidenceStatus")
        required_results = tuple(item for item in evaluations if item.required)
        if not required_results:
            raise ProfileContractError("at least one required condition result is required")

        has_unknown = bool(unknown) or any(
            item.result is ConditionResultStatus.INDETERMINATE
            for item in required_results
        )
        has_failure = any(
            item.result is ConditionResultStatus.NOT_SATISFIED
            for item in required_results
        )
        expected_status = (
            ProfileMatchStatus.INDETERMINATE
            if has_unknown
            else ProfileMatchStatus.NO_MATCH
            if has_failure
            else ProfileMatchStatus.MATCH
        )
        if self.match_status is not expected_status:
            raise ProfileContractError(
                "match_status is inconsistent with required condition results"
            )

        if expected_status is ProfileMatchStatus.INDETERMINATE:
            if self.evidence_status is not EvidenceStatus.UNKNOWN:
                raise ProfileContractError(
                    "INDETERMINATE ProfileMatch must use UNKNOWN evidence status"
                )
        else:
            expected_evidence = max(
                (item.evidence_status for item in required_results),
                key=lambda item: _EVIDENCE_RANK[item],
            )
            if self.evidence_status is not expected_evidence:
                raise ProfileContractError(
                    "evidence_status must preserve the least certain required evidence"
                )

        if not isinstance(self.provenance, EventProvenance):
            raise ProfileContractError("provenance must be EventProvenance")
        refs = _string_sequence(
            self.source_refs,
            "source_refs",
            maximum=MAX_PROFILE_SOURCE_REFS,
        )
        if not {self.event_id, self.appraisal_profile_id}.issubset(refs):
            raise ProfileContractError(
                "source_refs must include event_id and appraisal_profile_id"
            )
        if not set(self.provenance.evidence_refs).issubset(refs):
            raise ProfileContractError(
                "provenance evidence_refs must be included in source_refs"
            )
        object.__setattr__(self, "source_refs", refs)

        if self.confidence is not None:
            confidence = _finite_number(self.confidence, "confidence")
            if not 0.0 <= confidence <= 1.0:
                raise ProfileContractError("confidence must be within [0, 1]")
            object.__setattr__(self, "confidence", confidence)

        diagnostics = _string_sequence(
            self.diagnostics,
            "diagnostics",
            maximum=MAX_PROFILE_MATCH_DIAGNOSTICS,
            allow_empty=True,
        )
        object.__setattr__(self, "diagnostics", diagnostics)
        if (
            isinstance(self.schema_version, bool)
            or not isinstance(self.schema_version, int)
            or self.schema_version != PROFILE_SCHEMA_VERSION
        ):
            raise ProfileContractError(
                f"unsupported ProfileMatch schema_version: {self.schema_version!r}"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "match_id": self.match_id,
            "profile_id": self.profile_id,
            "profile_version": self.profile_version,
            "event_id": self.event_id,
            "appraisal_profile_id": self.appraisal_profile_id,
            "evaluated_at": self.evaluated_at.isoformat(),
            "required_dimensions": list(self.required_dimensions),
            "optional_dimensions": list(self.optional_dimensions),
            "unknown_required_dimensions": list(self.unknown_required_dimensions),
            "condition_results": [item.to_dict() for item in self.condition_results],
            "coverage": self.coverage,
            "match_status": self.match_status.value,
            "evidence_status": self.evidence_status.value,
            "source_refs": list(self.source_refs),
            "provenance": self.provenance.to_dict(),
            "correlation_id": self.correlation_id,
            "algorithm_id": self.algorithm_id,
            "algorithm_version": self.algorithm_version,
            "producer": self.producer,
            "confidence": self.confidence,
            "diagnostics": list(self.diagnostics),
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "ProfileMatch":
        data = _exact_fields(
            payload,
            {
                "match_id",
                "profile_id",
                "profile_version",
                "event_id",
                "appraisal_profile_id",
                "evaluated_at",
                "required_dimensions",
                "optional_dimensions",
                "unknown_required_dimensions",
                "condition_results",
                "coverage",
                "match_status",
                "evidence_status",
                "source_refs",
                "provenance",
                "correlation_id",
                "algorithm_id",
                "algorithm_version",
                "producer",
                "confidence",
                "diagnostics",
                "schema_version",
            },
            "ProfileMatch",
        )
        if not isinstance(data["condition_results"], (list, tuple)):
            raise ProfileContractError("condition_results must be a JSON array")
        try:
            match_status = ProfileMatchStatus(data["match_status"])
            evidence_status = EvidenceStatus(data["evidence_status"])
        except (TypeError, ValueError) as exc:
            raise ProfileContractError("unsupported ProfileMatch status") from exc
        return cls(
            match_id=data["match_id"],
            profile_id=data["profile_id"],
            profile_version=data["profile_version"],
            event_id=data["event_id"],
            appraisal_profile_id=data["appraisal_profile_id"],
            evaluated_at=_parse_timestamp(data["evaluated_at"], "evaluated_at"),
            required_dimensions=_string_sequence(
                data["required_dimensions"],
                "required_dimensions",
                dimension_names=True,
            ),
            optional_dimensions=_string_sequence(
                data["optional_dimensions"],
                "optional_dimensions",
                dimension_names=True,
                allow_empty=True,
            ),
            unknown_required_dimensions=_string_sequence(
                data["unknown_required_dimensions"],
                "unknown_required_dimensions",
                dimension_names=True,
                allow_empty=True,
            ),
            condition_results=tuple(
                ConditionEvaluation.from_dict(item)
                for item in data["condition_results"]
            ),
            coverage=data["coverage"],
            match_status=match_status,
            evidence_status=evidence_status,
            source_refs=_string_sequence(
                data["source_refs"],
                "source_refs",
                maximum=MAX_PROFILE_SOURCE_REFS,
            ),
            provenance=EventProvenance.from_dict(data["provenance"]),
            correlation_id=data["correlation_id"],
            algorithm_id=data["algorithm_id"],
            algorithm_version=data["algorithm_version"],
            producer=data["producer"],
            confidence=data["confidence"],
            diagnostics=_string_sequence(
                data["diagnostics"],
                "diagnostics",
                maximum=MAX_PROFILE_MATCH_DIAGNOSTICS,
                allow_empty=True,
            ),
            schema_version=data["schema_version"],
        )


def validate_profile_definition(value: object) -> ProfileDefinition:
    """Validate an existing definition or strictly deserialize a mapping."""
    if isinstance(value, ProfileDefinition):
        return value
    if isinstance(value, Mapping):
        return ProfileDefinition.from_dict(value)
    raise ProfileContractError(
        "profile definition must be ProfileDefinition or a serialized mapping"
    )


def validate_profile_match(value: object) -> ProfileMatch:
    """Validate an existing match or strictly deserialize a mapping."""
    if isinstance(value, ProfileMatch):
        return value
    if isinstance(value, Mapping):
        return ProfileMatch.from_dict(value)
    raise ProfileContractError(
        "profile match must be ProfileMatch or a serialized mapping"
    )


def validate_profile_catalog(
    profiles: tuple[ProfileDefinition, ...] | list[ProfileDefinition],
) -> tuple[ProfileDefinition, ...]:
    """Return a validated, immutable catalog without selecting a profile."""
    if not isinstance(profiles, (tuple, list)):
        raise ProfileContractError("profiles must be a tuple or list")
    if len(profiles) > MAX_PROFILE_CATALOG_SIZE:
        raise ProfileContractError(
            f"profile catalog exceeds {MAX_PROFILE_CATALOG_SIZE} entries"
        )
    validated = tuple(validate_profile_definition(item) for item in profiles)
    keys = tuple((item.profile_id, item.version) for item in validated)
    if len(keys) != len(set(keys)):
        raise ProfileContractError(
            "profile catalog contains duplicate profile_id/version pairs"
        )
    return validated


__all__ = [
    "PROFILE_SCHEMA_VERSION",
    "PROFILE_CONTRACTS_ALGORITHM_VERSION",
    "MAX_PROFILE_CONDITIONS",
    "MAX_PROFILE_DIMENSIONS",
    "MAX_PROFILE_CATALOG_SIZE",
    "ProfileConditionOperator",
    "ConditionResultStatus",
    "ProfileMatchStatus",
    "ProfileContractError",
    "ProfileCondition",
    "EvidencePolicy",
    "ProfileDefinition",
    "EmotionProfile",
    "ConditionEvaluation",
    "ProfileMatch",
    "validate_profile_definition",
    "validate_profile_match",
    "validate_profile_catalog",
]
