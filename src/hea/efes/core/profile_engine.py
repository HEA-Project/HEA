"""Deterministic evaluation of declarative EFES emotion profiles.

The engine evaluates validated AppraisalProfile data only. It does not read
free-form text, infer missing values, select a single winning profile, create
episodes, or execute component templates.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from hashlib import sha256
import math
import re
from typing import Any

from .contracts import (
    SCHEMA_VERSION,
    AppraisalDimension,
    AppraisalProfile,
    EvidenceStatus,
    EventProvenance,
)
from .profiles import (
    MAX_PROFILE_MATCH_DIAGNOSTICS,
    MAX_PROFILE_SOURCE_REFS,
    ConditionEvaluation,
    ConditionResultStatus,
    ProfileCondition,
    ProfileConditionOperator,
    ProfileDefinition,
    ProfileMatch,
    ProfileMatchStatus,
    validate_profile_catalog,
)


PROFILE_ENGINE_ID = "efes.emotion_profile_engine"
PROFILE_ENGINE_ALGORITHM_VERSION = "efes-profile-engine-v1"
PROFILE_ENGINE_PRODUCER = "efes.profile_engine"
_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class ProfileEngineError(RuntimeError):
    """Base error raised by the deterministic profile engine."""


class ProfileEngineInputError(ProfileEngineError, ValueError):
    """Raised when appraisal input cannot be evaluated safely."""


class ProfileEngineCompatibilityError(ProfileEngineError):
    """Raised when a known appraisal dimension conflicts with a condition schema."""


def _safe_identifier(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise ProfileEngineInputError(f"{field_name} must be a safe identifier")
    return value


def _timestamp(value: object, field_name: str) -> datetime:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        raise ProfileEngineInputError(
            f"{field_name} must be a timezone-aware datetime"
        )
    return value.astimezone(timezone.utc)


def _json_equal(left: Any, right: Any) -> bool:
    """Compare JSON values without Python's bool-is-an-int equality surprise."""
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left is right

    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return math.isfinite(float(left)) and math.isfinite(float(right)) and left == right

    if isinstance(left, Mapping) or isinstance(right, Mapping):
        if not isinstance(left, Mapping) or not isinstance(right, Mapping):
            return False
        if set(left) != set(right):
            return False
        return all(_json_equal(left[key], right[key]) for key in left)

    if isinstance(left, (tuple, list)) or isinstance(right, (tuple, list)):
        if not isinstance(left, (tuple, list)) or not isinstance(right, (tuple, list)):
            return False
        return len(left) == len(right) and all(
            _json_equal(a, b) for a, b in zip(left, right)
        )

    return type(left) is type(right) and left == right


def _condition_satisfied(condition: ProfileCondition, value: Any) -> bool:
    operator = condition.operator
    expected = condition.expected

    if operator is ProfileConditionOperator.EQUALS:
        return _json_equal(value, expected)
    if operator is ProfileConditionOperator.NOT_EQUALS:
        return not _json_equal(value, expected)
    if operator is ProfileConditionOperator.GREATER_THAN:
        return value > expected
    if operator is ProfileConditionOperator.GREATER_OR_EQUAL:
        return value >= expected
    if operator is ProfileConditionOperator.LESS_THAN:
        return value < expected
    if operator is ProfileConditionOperator.LESS_OR_EQUAL:
        return value <= expected
    if operator is ProfileConditionOperator.IN:
        return any(_json_equal(value, candidate) for candidate in expected)

    # ProfileCondition validates the enum, so this branch is defensive only.
    raise ProfileEngineCompatibilityError("profile contains an unsupported condition operator")


def _stable_id(prefix: str, *parts: str) -> str:
    payload = "\x1f".join(parts).encode("utf-8")
    return f"{prefix}:{sha256(payload).hexdigest()[:32]}"


def _check_dimension_compatibility(
    profile: ProfileDefinition,
    appraisal: AppraisalProfile,
) -> None:
    """Reject known dimension/condition type or scale mismatches before output."""
    for condition in profile.conditions:
        dimension = appraisal.dimensions.get(condition.dimension)
        if dimension is None or dimension.status is EvidenceStatus.UNKNOWN:
            continue
        if dimension.scale != condition.scale:
            raise ProfileEngineCompatibilityError(
                "appraisal dimension scale is incompatible with profile condition "
                f"{condition.condition_id!r} ({condition.dimension!r})"
            )


def _evaluate_condition(
    condition: ProfileCondition,
    appraisal: AppraisalProfile,
    allowed_statuses: frozenset[EvidenceStatus],
    minimum_provenance_refs: int,
) -> tuple[ConditionEvaluation, str | None]:
    dimension = appraisal.dimensions.get(condition.dimension)
    if dimension is None:
        return (
            ConditionEvaluation(
                condition_id=condition.condition_id,
                dimension=condition.dimension,
                result=ConditionResultStatus.INDETERMINATE,
                evidence_status=EvidenceStatus.UNKNOWN,
                required=condition.required,
            ),
            "dimension_missing",
        )

    refs = dimension.provenance
    if len(refs) > MAX_PROFILE_SOURCE_REFS:
        raise ProfileEngineInputError(
            f"dimension {condition.dimension!r} has too many provenance references"
        )
    if dimension.status is EvidenceStatus.UNKNOWN:
        return (
            ConditionEvaluation(
                condition_id=condition.condition_id,
                dimension=condition.dimension,
                result=ConditionResultStatus.INDETERMINATE,
                evidence_status=EvidenceStatus.UNKNOWN,
                required=condition.required,
                source_refs=refs,
            ),
            "evidence_unknown",
        )

    if dimension.status not in allowed_statuses:
        return (
            ConditionEvaluation(
                condition_id=condition.condition_id,
                dimension=condition.dimension,
                result=ConditionResultStatus.INDETERMINATE,
                evidence_status=EvidenceStatus.UNKNOWN,
                required=condition.required,
                source_refs=refs,
            ),
            "evidence_status_not_allowed",
        )

    if len(refs) < minimum_provenance_refs:
        return (
            ConditionEvaluation(
                condition_id=condition.condition_id,
                dimension=condition.dimension,
                result=ConditionResultStatus.INDETERMINATE,
                evidence_status=EvidenceStatus.UNKNOWN,
                required=condition.required,
                source_refs=refs,
            ),
            "provenance_insufficient",
        )

    satisfied = _condition_satisfied(condition, dimension.value)
    return (
        ConditionEvaluation(
            condition_id=condition.condition_id,
            dimension=condition.dimension,
            result=(
                ConditionResultStatus.SATISFIED
                if satisfied
                else ConditionResultStatus.NOT_SATISFIED
            ),
            evidence_status=dimension.status,
            required=condition.required,
            source_refs=refs,
        ),
        None,
    )


class EmotionProfileEngine:
    """Evaluate a bounded catalog of profiles against one AppraisalProfile.

    The source event type is required explicitly because AppraisalProfile v1
    intentionally contains no event_type field. Each enabled profile accepting
    that event type is evaluated independently; unsupported and disabled
    profiles are skipped. Results retain input catalog identity/version and do
    not designate a winner.
    """

    def __init__(
        self,
        profiles: tuple[ProfileDefinition, ...] | list[ProfileDefinition],
        *,
        engine_id: str = PROFILE_ENGINE_ID,
        algorithm_version: str = PROFILE_ENGINE_ALGORITHM_VERSION,
        producer: str = PROFILE_ENGINE_PRODUCER,
    ) -> None:
        self._profiles = tuple(
            sorted(
                validate_profile_catalog(profiles),
                key=lambda item: (item.profile_id, item.version),
            )
        )
        self._engine_id = _safe_identifier(engine_id, "engine_id")
        self._algorithm_version = _safe_identifier(
            algorithm_version, "algorithm_version"
        )
        self._producer = _safe_identifier(producer, "producer")

    @property
    def profiles(self) -> tuple[ProfileDefinition, ...]:
        """The immutable, validated catalog in deterministic order."""
        return self._profiles

    def evaluate(
        self,
        appraisal_profile: AppraisalProfile,
        *,
        event_type: str,
        evaluated_at: datetime | None = None,
        correlation_id: str | None = None,
    ) -> tuple[ProfileMatch, ...]:
        """Evaluate all enabled profiles applicable to event_type.

        When evaluated_at is omitted, AppraisalProfile.created_at is used,
        keeping identical input references and configuration reproducible.
        """
        if not isinstance(appraisal_profile, AppraisalProfile):
            raise TypeError("appraisal_profile must be an AppraisalProfile")
        if appraisal_profile.schema_version != SCHEMA_VERSION:
            raise ProfileEngineCompatibilityError(
                f"unsupported AppraisalProfile schema_version: "
                f"{appraisal_profile.schema_version}"
            )
        event_type = _safe_identifier(event_type, "event_type")
        timestamp = _timestamp(
            appraisal_profile.created_at if evaluated_at is None else evaluated_at,
            "evaluated_at",
        )
        correlation = (
            _safe_identifier(correlation_id, "correlation_id")
            if correlation_id is not None
            else _stable_id(
                "correlation",
                appraisal_profile.event_id,
                appraisal_profile.profile_id,
            )
        )

        results: list[ProfileMatch] = []
        for profile in self._profiles:
            if not profile.enabled or event_type not in profile.valid_event_types:
                continue
            results.append(
                self._evaluate_one(
                    profile,
                    appraisal_profile,
                    timestamp=timestamp,
                    correlation_id=correlation,
                )
            )
        return tuple(results)

    def _evaluate_one(
        self,
        profile: ProfileDefinition,
        appraisal: AppraisalProfile,
        *,
        timestamp: datetime,
        correlation_id: str,
    ) -> ProfileMatch:
        _check_dimension_compatibility(profile, appraisal)

        allowed_statuses = frozenset(profile.evidence_policy.allowed_statuses)
        evaluations: list[ConditionEvaluation] = []
        diagnostic_codes: list[str] = []
        for condition in profile.conditions:
            evaluation, diagnostic = _evaluate_condition(
                condition,
                appraisal,
                allowed_statuses,
                profile.evidence_policy.minimum_provenance_refs,
            )
            evaluations.append(evaluation)
            if diagnostic is not None and diagnostic not in diagnostic_codes:
                diagnostic_codes.append(diagnostic)

        required = tuple(item for item in evaluations if item.required)
        unknown_dimensions = tuple(
            sorted(
                {
                    item.dimension
                    for item in required
                    if item.result is ConditionResultStatus.INDETERMINATE
                }
            )
        )
        has_unknown = bool(unknown_dimensions)
        has_failure = any(
            item.result is ConditionResultStatus.NOT_SATISFIED for item in required
        )
        status = (
            ProfileMatchStatus.INDETERMINATE
            if has_unknown
            else ProfileMatchStatus.NO_MATCH
            if has_failure
            else ProfileMatchStatus.MATCH
        )
        evidence_status = (
            EvidenceStatus.UNKNOWN
            if has_unknown
            else max(
                (item.evidence_status for item in required),
                key={
                    EvidenceStatus.OBSERVED: 0,
                    EvidenceStatus.DERIVED: 1,
                    EvidenceStatus.INFERRED: 2,
                    EvidenceStatus.UNKNOWN: 3,
                }.__getitem__,
            )
        )
        coverage = (
            len(profile.required_dimensions) - len(unknown_dimensions)
        ) / len(profile.required_dimensions)

        refs: list[str] = [appraisal.event_id, appraisal.profile_id]
        for evaluation in evaluations:
            for ref in evaluation.source_refs:
                if ref not in refs:
                    refs.append(ref)
        if len(refs) > MAX_PROFILE_SOURCE_REFS:
            raise ProfileEngineInputError(
                f"profile evaluation requires {len(refs)} source references; "
                f"maximum is {MAX_PROFILE_SOURCE_REFS}"
            )

        provenance = EventProvenance(
            origin=appraisal.evaluator_id,
            method="emotion_profile_match",
            evidence_refs=tuple(refs),
        )
        match_id = _stable_id(
            "match",
            profile.profile_id,
            profile.version,
            appraisal.event_id,
            appraisal.profile_id,
            self._algorithm_version,
        )
        return ProfileMatch(
            match_id=match_id,
            profile_id=profile.profile_id,
            profile_version=profile.version,
            event_id=appraisal.event_id,
            appraisal_profile_id=appraisal.profile_id,
            evaluated_at=timestamp,
            required_dimensions=profile.required_dimensions,
            optional_dimensions=profile.optional_dimensions,
            unknown_required_dimensions=unknown_dimensions,
            condition_results=tuple(evaluations),
            coverage=coverage,
            match_status=status,
            evidence_status=evidence_status,
            source_refs=tuple(refs),
            provenance=provenance,
            correlation_id=correlation_id,
            algorithm_id=self._engine_id,
            algorithm_version=self._algorithm_version,
            producer=self._producer,
            confidence=None,
            diagnostics=tuple(diagnostic_codes[:MAX_PROFILE_MATCH_DIAGNOSTICS]),
        )


__all__ = [
    "PROFILE_ENGINE_ID",
    "PROFILE_ENGINE_ALGORITHM_VERSION",
    "PROFILE_ENGINE_PRODUCER",
    "ProfileEngineError",
    "ProfileEngineInputError",
    "ProfileEngineCompatibilityError",
    "EmotionProfileEngine",
]
