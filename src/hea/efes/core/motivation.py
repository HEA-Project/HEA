"""Non-executable motivational tendency proposals for EFES.

The engine converts explicit appraisal conditions into typed internal
priorities. It does not perform actions, call tools, write memory or grant
Host/ACP capabilities.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
import math
import re
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from .appraisal import AppraisalProfile
from .contracts import EvidenceStatus
from .episodes import EmotionEpisode, EpisodeState


_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_DIMENSION_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
MOTIVATION_ALGORITHM_VERSION = "efes-motivation-v1"
MAX_TENDENCY_TTL_SECONDS = 86_400
MAX_MOTIVATION_RULES = 128
MAX_MOTIVATION_PROPOSALS = 64


class MotivationError(ValueError):
    """Raised when a motivation rule or proposal violates its contract."""


class TendencyKind(str, Enum):
    ATTEND = "attend"
    EXPLORE = "explore"
    SEEK_INFORMATION = "seek_information"
    MAINTAIN = "maintain"
    REVIEW = "review"
    WAIT = "wait"
    CONSERVE_RESOURCES = "conserve_resources"
    APPROACH = "approach"
    WITHDRAW = "withdraw"
    REPAIR = "repair"
    REQUEST_CONTEXT = "request_context"


class ConditionOperator(str, Enum):
    GREATER_THAN_OR_EQUAL = "gte"
    LESS_THAN_OR_EQUAL = "lte"
    BETWEEN = "between"


def _safe_id(value: object, name: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise MotivationError(f"{name} must be a safe identifier")
    return value


def _utc(value: object, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise MotivationError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _finite(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MotivationError(f"{name} must be a finite number")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise MotivationError(f"{name} is outside numeric range") from exc
    if not math.isfinite(result):
        raise MotivationError(f"{name} must be finite")
    return result


@dataclass(frozen=True, slots=True)
class AppraisalCondition:
    """One numeric predicate over a named appraisal dimension."""

    dimension_name: str
    operator: ConditionOperator
    threshold: float
    upper_threshold: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.dimension_name, str) or not _DIMENSION_NAME.fullmatch(self.dimension_name):
            raise MotivationError("dimension_name must be lowercase snake_case")
        if not isinstance(self.operator, ConditionOperator):
            raise MotivationError("operator must be a ConditionOperator")
        object.__setattr__(self, "threshold", _finite(self.threshold, "threshold"))
        if self.operator is ConditionOperator.BETWEEN:
            if self.upper_threshold is None:
                raise MotivationError("BETWEEN requires upper_threshold")
            upper = _finite(self.upper_threshold, "upper_threshold")
            if upper < self.threshold:
                raise MotivationError("upper_threshold must be >= threshold")
            object.__setattr__(self, "upper_threshold", upper)
        elif self.upper_threshold is not None:
            raise MotivationError("upper_threshold is only valid for BETWEEN")

    def to_dict(self) -> dict[str, Any]:
        return {
            "dimension_name": self.dimension_name,
            "operator": self.operator.value,
            "threshold": self.threshold,
            "upper_threshold": self.upper_threshold,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "AppraisalCondition":
        fields = {"dimension_name", "operator", "threshold", "upper_threshold"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise MotivationError("AppraisalCondition has missing or unexpected fields")
        try:
            return cls(
                dimension_name=payload["dimension_name"],
                operator=ConditionOperator(payload["operator"]),
                threshold=payload["threshold"],
                upper_threshold=payload["upper_threshold"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, MotivationError):
                raise
            raise MotivationError("invalid serialized appraisal condition") from exc


@dataclass(frozen=True, slots=True)
class TendencyRule:
    """Declarative rule that emits a non-executable internal priority proposal."""

    rule_id: str
    version: str
    kind: TendencyKind
    conditions: tuple[AppraisalCondition, ...]
    priority: float
    urgency: float
    ttl_seconds: float
    enabled: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "rule_id", _safe_id(self.rule_id, "rule_id"))
        object.__setattr__(self, "version", _safe_id(self.version, "version"))
        if not isinstance(self.kind, TendencyKind):
            raise MotivationError("kind must be a TendencyKind")
        conditions = tuple(self.conditions)
        if not conditions or any(not isinstance(item, AppraisalCondition) for item in conditions):
            raise MotivationError("a tendency rule requires typed conditions")
        names = [item.dimension_name for item in conditions]
        if len(names) != len(set(names)):
            raise MotivationError("a rule cannot repeat an appraisal dimension")
        object.__setattr__(self, "conditions", conditions)
        priority = _finite(self.priority, "priority")
        urgency = _finite(self.urgency, "urgency")
        ttl = _finite(self.ttl_seconds, "ttl_seconds")
        if not 0.0 <= priority <= 1.0 or not 0.0 <= urgency <= 1.0:
            raise MotivationError("priority and urgency must be within [0, 1]")
        if not 0.0 < ttl <= MAX_TENDENCY_TTL_SECONDS:
            raise MotivationError(
                f"ttl_seconds must be within (0, {MAX_TENDENCY_TTL_SECONDS}]"
            )
        if not isinstance(self.enabled, bool):
            raise MotivationError("enabled must be boolean")
        object.__setattr__(self, "priority", priority)
        object.__setattr__(self, "urgency", urgency)
        object.__setattr__(self, "ttl_seconds", ttl)

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule_id": self.rule_id,
            "version": self.version,
            "kind": self.kind.value,
            "conditions": [item.to_dict() for item in self.conditions],
            "priority": self.priority,
            "urgency": self.urgency,
            "ttl_seconds": self.ttl_seconds,
            "enabled": self.enabled,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "TendencyRule":
        fields = {
            "rule_id", "version", "kind", "conditions", "priority",
            "urgency", "ttl_seconds", "enabled",
        }
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise MotivationError("TendencyRule has missing or unexpected fields")
        if not isinstance(payload["conditions"], (tuple, list)):
            raise MotivationError("conditions must be a JSON array")
        try:
            return cls(
                rule_id=payload["rule_id"],
                version=payload["version"],
                kind=TendencyKind(payload["kind"]),
                conditions=tuple(AppraisalCondition.from_dict(item) for item in payload["conditions"]),
                priority=payload["priority"],
                urgency=payload["urgency"],
                ttl_seconds=payload["ttl_seconds"],
                enabled=payload["enabled"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, MotivationError):
                raise
            raise MotivationError("invalid serialized tendency rule") from exc


@dataclass(frozen=True, slots=True)
class MotivationalTendency:
    """A bounded, non-executable proposal about internal processing priority."""

    tendency_id: str
    kind: TendencyKind
    priority: float
    urgency: float
    evidence_status: EvidenceStatus
    rule_id: str
    rule_version: str
    episode_id: str
    event_id: str
    appraisal_profile_id: str
    source_dimensions: tuple[str, ...]
    provenance: tuple[str, ...]
    created_at: datetime
    expires_at: datetime
    algorithm_version: str = MOTIVATION_ALGORITHM_VERSION
    schema_version: int = 1

    def __post_init__(self) -> None:
        for name in (
            "tendency_id", "rule_id", "rule_version", "episode_id",
            "event_id", "appraisal_profile_id", "algorithm_version",
        ):
            object.__setattr__(self, name, _safe_id(getattr(self, name), name))
        if not isinstance(self.kind, TendencyKind):
            raise MotivationError("kind must be a TendencyKind")
        if not isinstance(self.evidence_status, EvidenceStatus):
            raise MotivationError("evidence_status must be EvidenceStatus")
        object.__setattr__(self, "priority", _finite(self.priority, "priority"))
        object.__setattr__(self, "urgency", _finite(self.urgency, "urgency"))
        if not 0.0 <= self.priority <= 1.0 or not 0.0 <= self.urgency <= 1.0:
            raise MotivationError("priority and urgency must be within [0, 1]")
        if not isinstance(self.source_dimensions, (tuple, list)):
            raise MotivationError("source_dimensions must be a sequence")
        dimensions = tuple(self.source_dimensions)
        if not dimensions or any(not isinstance(item, str) or not _DIMENSION_NAME.fullmatch(item) for item in dimensions):
            raise MotivationError("source_dimensions must contain dimension names")
        if len(dimensions) != len(set(dimensions)):
            raise MotivationError("source_dimensions must not contain duplicates")
        object.__setattr__(self, "source_dimensions", dimensions)
        if not isinstance(self.provenance, (tuple, list)):
            raise MotivationError("provenance must be a sequence")
        refs = tuple(_safe_id(item, "provenance") for item in self.provenance)
        if not refs or len(refs) != len(set(refs)):
            raise MotivationError("provenance must be non-empty and unique")
        object.__setattr__(self, "provenance", refs)
        created = _utc(self.created_at, "created_at")
        expires = _utc(self.expires_at, "expires_at")
        if expires <= created or (expires - created).total_seconds() > MAX_TENDENCY_TTL_SECONDS:
            raise MotivationError("expires_at must be later and within the maximum TTL")
        object.__setattr__(self, "created_at", created)
        object.__setattr__(self, "expires_at", expires)
        if isinstance(self.schema_version, bool) or not isinstance(self.schema_version, int) or self.schema_version != 1:
            raise MotivationError("unsupported motivational tendency schema version")

    def is_valid_at(self, timestamp: datetime) -> bool:
        moment = _utc(timestamp, "timestamp")
        return self.created_at <= moment < self.expires_at

    def to_dict(self) -> dict[str, Any]:
        return {
            "tendency_id": self.tendency_id,
            "kind": self.kind.value,
            "priority": self.priority,
            "urgency": self.urgency,
            "evidence_status": self.evidence_status.value,
            "rule_id": self.rule_id,
            "rule_version": self.rule_version,
            "episode_id": self.episode_id,
            "event_id": self.event_id,
            "appraisal_profile_id": self.appraisal_profile_id,
            "source_dimensions": list(self.source_dimensions),
            "provenance": list(self.provenance),
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "algorithm_version": self.algorithm_version,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "MotivationalTendency":
        fields = {
            "tendency_id", "kind", "priority", "urgency", "evidence_status",
            "rule_id", "rule_version", "episode_id", "event_id",
            "appraisal_profile_id", "source_dimensions", "provenance",
            "created_at", "expires_at", "algorithm_version", "schema_version",
        }
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise MotivationError("MotivationalTendency has missing or unexpected fields")
        for name in ("source_dimensions", "provenance"):
            if not isinstance(payload[name], (tuple, list)):
                raise MotivationError(f"{name} must be a JSON array")
        try:
            return cls(
                tendency_id=payload["tendency_id"],
                kind=TendencyKind(payload["kind"]),
                priority=payload["priority"],
                urgency=payload["urgency"],
                evidence_status=EvidenceStatus(payload["evidence_status"]),
                rule_id=payload["rule_id"],
                rule_version=payload["rule_version"],
                episode_id=payload["episode_id"],
                event_id=payload["event_id"],
                appraisal_profile_id=payload["appraisal_profile_id"],
                source_dimensions=tuple(payload["source_dimensions"]),
                provenance=tuple(payload["provenance"]),
                created_at=datetime.fromisoformat(payload["created_at"]),
                expires_at=datetime.fromisoformat(payload["expires_at"]),
                algorithm_version=payload["algorithm_version"],
                schema_version=payload["schema_version"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, MotivationError):
                raise
            raise MotivationError("invalid serialized motivational tendency") from exc


@dataclass(frozen=True, slots=True)
class MotivationDiagnostic:
    """Sanitized rule-evaluation diagnostic without raw event or payload data."""

    rule_id: str
    dimension_name: str
    code: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "rule_id", _safe_id(self.rule_id, "rule_id"))
        object.__setattr__(self, "dimension_name", _safe_id(self.dimension_name, "dimension_name"))
        object.__setattr__(self, "code", _safe_id(self.code, "code"))


@dataclass(frozen=True, slots=True)
class MotivationRunResult:
    """Immutable set of tendency proposals for one active episode/profile."""

    episode_id: str
    event_id: str
    appraisal_profile_id: str
    evaluated_at: datetime
    proposals: tuple[MotivationalTendency, ...]
    diagnostics: tuple[MotivationDiagnostic, ...]

    def __post_init__(self) -> None:
        for name in ("episode_id", "event_id", "appraisal_profile_id"):
            object.__setattr__(self, name, _safe_id(getattr(self, name), name))
        object.__setattr__(self, "evaluated_at", _utc(self.evaluated_at, "evaluated_at"))
        proposals = tuple(self.proposals)
        diagnostics = tuple(self.diagnostics)
        if any(not isinstance(item, MotivationalTendency) for item in proposals):
            raise TypeError("proposals must contain MotivationalTendency objects")
        for proposal in proposals:
            if (
                proposal.episode_id != self.episode_id
                or proposal.event_id != self.event_id
                or proposal.appraisal_profile_id != self.appraisal_profile_id
                or not proposal.is_valid_at(self.evaluated_at)
            ):
                raise MotivationError("proposal lineage/time does not match its run result")
        if any(not isinstance(item, MotivationDiagnostic) for item in diagnostics):
            raise TypeError("diagnostics must contain MotivationDiagnostic objects")
        if len(proposals) > MAX_MOTIVATION_PROPOSALS:
            raise MotivationError("too many motivational proposals")
        object.__setattr__(self, "proposals", proposals)
        object.__setattr__(self, "diagnostics", diagnostics)


class MotivationalEngine:
    """Evaluate versioned rules and emit internal, non-executable tendencies."""

    def __init__(
        self,
        rules: tuple[TendencyRule, ...] | list[TendencyRule],
        *,
        max_proposals: int = MAX_MOTIVATION_PROPOSALS,
    ) -> None:
        chosen = tuple(rules)
        if len(chosen) > MAX_MOTIVATION_RULES:
            raise MotivationError(f"too many rules; maximum is {MAX_MOTIVATION_RULES}")
        if any(not isinstance(item, TendencyRule) for item in chosen):
            raise TypeError("rules must contain TendencyRule objects")
        ids = [item.rule_id for item in chosen]
        if len(ids) != len(set(ids)):
            raise MotivationError("rule IDs must be unique")
        if isinstance(max_proposals, bool) or not isinstance(max_proposals, int) or not 1 <= max_proposals <= MAX_MOTIVATION_PROPOSALS:
            raise MotivationError(f"max_proposals must be within [1, {MAX_MOTIVATION_PROPOSALS}]")
        self._rules = chosen
        self._max_proposals = max_proposals

    @property
    def rules(self) -> tuple[TendencyRule, ...]:
        return self._rules

    def evaluate(
        self,
        profile: AppraisalProfile,
        episode: EmotionEpisode,
        *,
        evaluated_at: datetime,
    ) -> MotivationRunResult:
        if not isinstance(profile, AppraisalProfile):
            raise TypeError("profile must be an AppraisalProfile")
        if not isinstance(episode, EmotionEpisode):
            raise TypeError("episode must be an EmotionEpisode")
        timestamp = _utc(evaluated_at, "evaluated_at")
        if timestamp < profile.created_at or timestamp < episode.created_at or timestamp < episode.updated_at:
            raise MotivationError("evaluation timestamp cannot predate its appraisal profile or episode")
        if episode.event_id != profile.event_id or episode.appraisal_profile_id != profile.profile_id:
            raise MotivationError("episode and appraisal profile lineage do not match")
        if episode.state is not EpisodeState.ACTIVE:
            return MotivationRunResult(
                episode_id=episode.episode_id,
                event_id=profile.event_id,
                appraisal_profile_id=profile.profile_id,
                evaluated_at=timestamp,
                proposals=(),
                diagnostics=tuple(
                    MotivationDiagnostic(rule.rule_id, rule.conditions[0].dimension_name, "episode_not_active")
                    for rule in self._rules
                ),
            )

        proposals: list[MotivationalTendency] = []
        diagnostics: list[MotivationDiagnostic] = []
        for rule in self._rules:
            if not rule.enabled:
                continue
            matched = True
            statuses: list[EvidenceStatus] = []
            provenance: list[str] = [
                profile.profile_id,
                profile.event_id,
                episode.episode_id,
                rule.rule_id,
            ]
            for condition in rule.conditions:
                dimension = profile.dimensions.get(condition.dimension_name)
                if dimension is None:
                    diagnostics.append(
                        MotivationDiagnostic(rule.rule_id, condition.dimension_name, "dimension_missing")
                    )
                    matched = False
                    break
                if dimension.status is EvidenceStatus.UNKNOWN:
                    diagnostics.append(
                        MotivationDiagnostic(rule.rule_id, condition.dimension_name, "dimension_unknown")
                    )
                    matched = False
                    break
                if (
                    isinstance(dimension.value, bool)
                    or not isinstance(dimension.value, (int, float))
                    or dimension.scale is None
                ):
                    diagnostics.append(
                        MotivationDiagnostic(rule.rule_id, condition.dimension_name, "dimension_not_numeric")
                    )
                    matched = False
                    break
                numeric = float(dimension.value)
                if (
                    not dimension.scale.minimum <= condition.threshold <= dimension.scale.maximum
                    or (
                        condition.upper_threshold is not None
                        and not dimension.scale.minimum <= condition.upper_threshold <= dimension.scale.maximum
                    )
                ):
                    diagnostics.append(
                        MotivationDiagnostic(rule.rule_id, condition.dimension_name, "threshold_out_of_scale")
                    )
                    matched = False
                    break

                if condition.operator is ConditionOperator.GREATER_THAN_OR_EQUAL:
                    condition_matches = numeric >= condition.threshold
                elif condition.operator is ConditionOperator.LESS_THAN_OR_EQUAL:
                    condition_matches = numeric <= condition.threshold
                else:
                    assert condition.upper_threshold is not None
                    condition_matches = condition.threshold <= numeric <= condition.upper_threshold

                if not condition_matches:
                    matched = False
                    break
                statuses.append(dimension.status)
                provenance.extend(dimension.provenance)

            if not matched:
                continue

            evidence_status = (
                EvidenceStatus.INFERRED
                if EvidenceStatus.INFERRED in statuses
                else EvidenceStatus.DERIVED
            )
            identity = (
                f"{episode.episode_id}|{profile.profile_id}|{rule.rule_id}|"
                f"{rule.version}|{timestamp.isoformat()}"
            )
            tendency_id = f"tendency:{uuid5(NAMESPACE_URL, identity)}"
            proposals.append(
                MotivationalTendency(
                    tendency_id=tendency_id,
                    kind=rule.kind,
                    priority=rule.priority,
                    urgency=rule.urgency,
                    evidence_status=evidence_status,
                    rule_id=rule.rule_id,
                    rule_version=rule.version,
                    episode_id=episode.episode_id,
                    event_id=profile.event_id,
                    appraisal_profile_id=profile.profile_id,
                    source_dimensions=tuple(item.dimension_name for item in rule.conditions),
                    provenance=tuple(dict.fromkeys(provenance)),
                    created_at=timestamp,
                    expires_at=timestamp + timedelta(seconds=rule.ttl_seconds),
                )
            )
            if len(proposals) > self._max_proposals:
                raise MotivationError("evaluated rules exceed max_proposals")

        proposals.sort(key=lambda item: (-item.priority, -item.urgency, item.tendency_id))
        return MotivationRunResult(
            episode_id=episode.episode_id,
            event_id=profile.event_id,
            appraisal_profile_id=profile.profile_id,
            evaluated_at=timestamp,
            proposals=tuple(proposals),
            diagnostics=tuple(diagnostics),
        )
