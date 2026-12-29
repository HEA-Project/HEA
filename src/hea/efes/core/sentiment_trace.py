"""Explainable, metadata-only traces for deterministic sentiment evaluations."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from datetime import datetime, timedelta, timezone
import math
from typing import Any

from .sentiment import (
    DispositionUpdate, SentimentDirection, SentimentEvidence, SentimentEvaluationPolicy, SentimentStance,
)
from .contracts import EvidenceStatus


class SentimentTraceError(ValueError):
    """Invalid or incomplete input for a sentiment evaluation trace."""


class SentimentExclusionReason(str, Enum):
    OUTSIDE_EVIDENCE_WINDOW = "outside_evidence_window"
    STATUS_NOT_ALLOWED = "status_not_allowed"


@dataclass(frozen=True, slots=True)
class SentimentEvidenceExclusion:
    """Metadata-only record of why one candidate did not contribute."""

    evidence_id: str
    reason: SentimentExclusionReason
    observed_at: datetime
    status: EvidenceStatus
    additional_reasons: tuple[SentimentExclusionReason, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.evidence_id, str) or not self.evidence_id:
            raise SentimentTraceError("excluded evidence_id must be non-empty")
        if not isinstance(self.reason, SentimentExclusionReason):
            raise SentimentTraceError("exclusion reason is invalid")
        if not isinstance(self.observed_at, datetime) or self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise SentimentTraceError("excluded observed_at must be timezone-aware")
        object.__setattr__(self, "observed_at", self.observed_at.astimezone(timezone.utc))
        if not isinstance(self.status, EvidenceStatus):
            raise SentimentTraceError("excluded status must be EvidenceStatus")
        additional = tuple(self.additional_reasons)
        if any(not isinstance(item, SentimentExclusionReason) for item in additional):
            raise SentimentTraceError("additional exclusion reasons are invalid")
        if self.reason in additional or len(additional) != len(set(additional)):
            raise SentimentTraceError("exclusion reasons must be unique")
        object.__setattr__(self, "additional_reasons", additional)

    @property
    def reason_codes(self) -> tuple[SentimentExclusionReason, ...]:
        return (self.reason, *self.additional_reasons)


@dataclass(frozen=True, slots=True)
class SentimentEvidenceContribution:
    evidence_id: str
    event_ref: str
    direction: SentimentDirection
    strength: float
    status: EvidenceStatus
    importance: float | None
    observed_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.evidence_id, str) or not self.evidence_id:
            raise SentimentTraceError("evidence_id must be non-empty")
        if not isinstance(self.event_ref, str) or not self.event_ref:
            raise SentimentTraceError("event_ref must be non-empty")
        if not isinstance(self.direction, SentimentDirection):
            raise SentimentTraceError("direction must be SentimentDirection")
        if not isinstance(self.status, EvidenceStatus) or self.status is EvidenceStatus.UNKNOWN:
            raise SentimentTraceError("contribution status must be known")
        if isinstance(self.strength, bool) or not isinstance(self.strength, (int, float)) or not math.isfinite(float(self.strength)) or not 0 <= self.strength <= 1:
            raise SentimentTraceError("strength must be finite and within [0, 1]")
        if self.importance is not None and (
            isinstance(self.importance, bool) or not isinstance(self.importance, (int, float))
            or not math.isfinite(float(self.importance)) or not 0 <= self.importance <= 1
        ):
            raise SentimentTraceError("importance must be null or finite within [0, 1]")
        if not isinstance(self.observed_at, datetime) or self.observed_at.tzinfo is None or self.observed_at.utcoffset() is None:
            raise SentimentTraceError("observed_at must be timezone-aware")
        object.__setattr__(self, "observed_at", self.observed_at.astimezone(timezone.utc))


@dataclass(frozen=True, slots=True)
class SentimentEvaluationTrace:
    """Sanitized explanation of which structured evidence contributed to a disposition."""
    disposition_id: str
    target_ref: str
    policy_id: str
    policy_version: str
    evaluated_at: datetime
    contributions: tuple[SentimentEvidenceContribution, ...]
    excluded_evidence_ids: tuple[str, ...]
    positive_strength: float
    negative_strength: float
    normalized_balance: float | None
    stance: SentimentStance
    evidence_status: EvidenceStatus
    exclusions: tuple[SentimentEvidenceExclusion, ...] = ()

    def __post_init__(self) -> None:
        for name in ("disposition_id", "target_ref", "policy_id", "policy_version"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value:
                raise SentimentTraceError(f"{name} must be non-empty")
        if not isinstance(self.evaluated_at, datetime) or self.evaluated_at.tzinfo is None:
            raise SentimentTraceError("evaluated_at must be timezone-aware")
        object.__setattr__(self, "evaluated_at", self.evaluated_at.astimezone(timezone.utc))
        contributions = tuple(self.contributions)
        if any(not isinstance(item, SentimentEvidenceContribution) for item in contributions):
            raise SentimentTraceError("contributions must contain SentimentEvidenceContribution objects")
        ids = [item.evidence_id for item in contributions]
        if len(ids) != len(set(ids)):
            raise SentimentTraceError("contribution evidence IDs must be unique")
        excluded = tuple(self.excluded_evidence_ids)
        if any(not isinstance(item, str) or not item for item in excluded):
            raise SentimentTraceError("excluded evidence IDs must be non-empty strings")
        if len(excluded) != len(set(excluded)) or set(ids) & set(excluded):
            raise SentimentTraceError("included and excluded evidence IDs must be unique and disjoint")
        exclusions = tuple(self.exclusions)
        if any(not isinstance(item, SentimentEvidenceExclusion) for item in exclusions):
            raise SentimentTraceError("exclusions must contain SentimentEvidenceExclusion objects")
        if exclusions and {item.evidence_id for item in exclusions} != set(excluded):
            raise SentimentTraceError("exclusion reason records must match excluded_evidence_ids")
        object.__setattr__(self, "contributions", contributions)
        object.__setattr__(self, "excluded_evidence_ids", excluded)
        object.__setattr__(self, "exclusions", exclusions)
        positive = sum(
            item.strength for item in contributions
            if item.direction is SentimentDirection.SUPPORTS
        )
        negative = sum(
            item.strength for item in contributions
            if item.direction is SentimentDirection.OPPOSES
        )
        if abs(float(self.positive_strength) - positive) > 1e-9:
            raise SentimentTraceError("positive_strength does not match contributions")
        if abs(float(self.negative_strength) - negative) > 1e-9:
            raise SentimentTraceError("negative_strength does not match contributions")
        object.__setattr__(self, "positive_strength", positive)
        object.__setattr__(self, "negative_strength", negative)
        total = positive + negative
        if not contributions and self.evidence_status is not EvidenceStatus.UNKNOWN:
            raise SentimentTraceError("empty trace must use UNKNOWN evidence status")
        if contributions and self.evidence_status is not EvidenceStatus.UNKNOWN:
            rank = {
                EvidenceStatus.OBSERVED: 0,
                EvidenceStatus.DERIVED: 1,
                EvidenceStatus.INFERRED: 2,
                EvidenceStatus.UNKNOWN: 3,
            }
            expected_status = max(
                (item.status for item in contributions), key=rank.__getitem__
            )
            if self.evidence_status is not expected_status:
                raise SentimentTraceError("trace evidence status does not match contributions")
        expected = (positive - negative) / total if total > 0 else None
        if self.normalized_balance is None:
            if expected is not None:
                raise SentimentTraceError("normalized_balance is missing despite non-zero evidence")
        elif (
            isinstance(self.normalized_balance, bool)
            or not isinstance(self.normalized_balance, (int, float))
            or not math.isfinite(float(self.normalized_balance))
            or expected is None
            or abs(float(self.normalized_balance) - expected) > 1e-9
        ):
            raise SentimentTraceError("normalized_balance does not match contributions")
        if not isinstance(self.stance, SentimentStance):
            raise SentimentTraceError("stance must be SentimentStance")
        if not isinstance(self.evidence_status, EvidenceStatus):
            raise SentimentTraceError("evidence_status must be EvidenceStatus")

    @classmethod
    def from_update(
        cls,
        update: DispositionUpdate,
        evidence: tuple[SentimentEvidence, ...] | list[SentimentEvidence],
        policy: SentimentEvaluationPolicy,
        *,
        evaluated_at: datetime,
    ) -> "SentimentEvaluationTrace":
        if not isinstance(update, DispositionUpdate):
            raise TypeError("update must be a DispositionUpdate")
        if not isinstance(policy, SentimentEvaluationPolicy):
            raise TypeError("policy must be a SentimentEvaluationPolicy")
        if not isinstance(evidence, (tuple, list)) or any(
            not isinstance(item, SentimentEvidence) for item in evidence
        ):
            raise SentimentTraceError("evidence must contain SentimentEvidence objects")
        by_id = {}
        for item in evidence:
            if item.evidence_id in by_id:
                raise SentimentTraceError("input evidence IDs must be unique")
            if item.target_ref != update.disposition.target_ref:
                raise SentimentTraceError("trace evidence target does not match the disposition")
            by_id[item.evidence_id] = item
        timestamp = evaluated_at
        if not isinstance(timestamp, datetime) or timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise SentimentTraceError("evaluated_at must be timezone-aware")
        timestamp = timestamp.astimezone(timezone.utc)
        selected = tuple(update.evidence_ids)
        missing = set(selected) - set(by_id)
        if missing:
            raise SentimentTraceError("trace is missing evidence referenced by the update")
        contributions = tuple(
            SentimentEvidenceContribution(
                evidence_id=by_id[item_id].evidence_id,
                event_ref=by_id[item_id].event_ref,
                direction=by_id[item_id].direction,
                strength=by_id[item_id].strength,
                status=by_id[item_id].status,
                importance=by_id[item_id].importance,
                observed_at=by_id[item_id].observed_at,
            )
            for item_id in selected
        )
        selected_set = set(selected)
        window_start = timestamp - timedelta(seconds=policy.evidence_window_seconds)
        exclusions = []
        for item_id, item in sorted(by_id.items()):
            if item_id in selected_set:
                continue
            reasons = []
            if item.observed_at < window_start:
                reasons.append(SentimentExclusionReason.OUTSIDE_EVIDENCE_WINDOW)
            if item.status not in policy.allowed_statuses:
                reasons.append(SentimentExclusionReason.STATUS_NOT_ALLOWED)
            if not reasons:
                raise SentimentTraceError(
                    "unselected evidence has no matching policy exclusion reason"
                )
            exclusions.append(SentimentEvidenceExclusion(
                evidence_id=item.evidence_id,
                reason=reasons[0],
                observed_at=item.observed_at,
                status=item.status,
                additional_reasons=tuple(reasons[1:]),
            ))
        positive = sum(
            item.strength for item in contributions
            if item.direction is SentimentDirection.SUPPORTS
        )
        negative = sum(
            item.strength for item in contributions
            if item.direction is SentimentDirection.OPPOSES
        )
        total = positive + negative
        return cls(
            disposition_id=update.disposition.disposition_id,
            target_ref=update.disposition.target_ref,
            policy_id=update.disposition.policy_id,
            policy_version=update.disposition.policy_version,
            evaluated_at=timestamp,
            contributions=contributions,
            excluded_evidence_ids=tuple(item.evidence_id for item in exclusions),
            positive_strength=positive,
            negative_strength=negative,
            normalized_balance=(positive - negative) / total if total > 0 else None,
            stance=update.disposition.stance,
            evidence_status=update.disposition.evidence_status,
            exclusions=tuple(exclusions),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "disposition_id": self.disposition_id,
            "target_ref": self.target_ref,
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "evaluated_at": self.evaluated_at.isoformat(),
            "contributions": [
                {
                    "evidence_id": item.evidence_id,
                    "event_ref": item.event_ref,
                    "direction": item.direction.value,
                    "strength": item.strength,
                    "status": item.status.value,
                    "importance": item.importance,
                    "observed_at": item.observed_at.isoformat(),
                }
                for item in self.contributions
            ],
            "excluded_evidence_ids": list(self.excluded_evidence_ids),
            "exclusions": [
                {
                    "evidence_id": item.evidence_id,
                    "reason": item.reason.value,
                    "reasons": [reason.value for reason in item.reason_codes],
                    "observed_at": item.observed_at.isoformat(),
                    "status": item.status.value,
                }
                for item in self.exclusions
            ],
            "positive_strength": self.positive_strength,
            "negative_strength": self.negative_strength,
            "normalized_balance": self.normalized_balance,
            "stance": self.stance.value,
            "evidence_status": self.evidence_status.value,
        }


@dataclass(frozen=True, slots=True)
class SentimentEvaluationResult:
    """A normal disposition proposal paired with its sanitized diagnostic trace."""
    update: DispositionUpdate
    trace: SentimentEvaluationTrace

    def __post_init__(self) -> None:
        if not isinstance(self.update, DispositionUpdate):
            raise TypeError("update must be a DispositionUpdate")
        if not isinstance(self.trace, SentimentEvaluationTrace):
            raise TypeError("trace must be a SentimentEvaluationTrace")
        disposition = self.update.disposition
        if disposition.disposition_id != self.trace.disposition_id:
            raise SentimentTraceError("trace does not describe the supplied disposition update")
        if disposition.updated_at != self.trace.evaluated_at:
            raise SentimentTraceError("trace timestamp does not match the disposition update")
        if (
            disposition.target_ref != self.trace.target_ref
            or disposition.policy_id != self.trace.policy_id
            or disposition.policy_version != self.trace.policy_version
            or disposition.stance is not self.trace.stance
            or disposition.evidence_status is not self.trace.evidence_status
        ):
            raise SentimentTraceError("trace metadata does not match the disposition update")
