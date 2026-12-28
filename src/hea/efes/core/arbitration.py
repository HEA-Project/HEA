"""Deterministic arbitration of motivational proposals; never executes actions."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import re
from typing import Any

from .motivation import (
    MAX_MOTIVATION_PROPOSALS,
    MotivationRunResult,
    MotivationalTendency,
    TendencyKind,
)


_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
ARBITRATION_ALGORITHM_VERSION = "efes-motivation-arbitration-v1"
MAX_CONFLICT_RULES = 128


class ArbitrationError(ValueError):
    """Raised when an arbitration policy or result is invalid."""


class SuppressionReason(str, Enum):
    PREFERRED_KIND = "preferred_kind"
    PRIORITY = "priority"
    CAPACITY_LIMIT = "capacity_limit"


def _safe_id(value: object, name: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise ArbitrationError(f"{name} must be a safe identifier")
    return value


def _utc(value: object, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ArbitrationError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class TendencyConflictRule:
    """Declares two tendency kinds mutually exclusive within one run."""

    conflict_id: str
    first_kind: TendencyKind
    second_kind: TendencyKind
    preferred_kind: TendencyKind | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "conflict_id", _safe_id(self.conflict_id, "conflict_id"))
        if not isinstance(self.first_kind, TendencyKind) or not isinstance(self.second_kind, TendencyKind):
            raise ArbitrationError("conflict endpoints must be TendencyKind values")
        if self.first_kind is self.second_kind:
            raise ArbitrationError("a conflict rule must reference two distinct tendency kinds")
        if self.preferred_kind is not None and self.preferred_kind not in (
            self.first_kind, self.second_kind
        ):
            raise ArbitrationError("preferred_kind must be one of the conflict endpoints")

    def pair_key(self) -> frozenset[TendencyKind]:
        return frozenset((self.first_kind, self.second_kind))

    def to_dict(self) -> dict[str, Any]:
        return {
            "conflict_id": self.conflict_id,
            "first_kind": self.first_kind.value,
            "second_kind": self.second_kind.value,
            "preferred_kind": self.preferred_kind.value if self.preferred_kind else None,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "TendencyConflictRule":
        fields = {"conflict_id", "first_kind", "second_kind", "preferred_kind"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise ArbitrationError("TendencyConflictRule has missing or unexpected fields")
        try:
            return cls(
                conflict_id=payload["conflict_id"],
                first_kind=TendencyKind(payload["first_kind"]),
                second_kind=TendencyKind(payload["second_kind"]),
                preferred_kind=(
                    TendencyKind(payload["preferred_kind"])
                    if payload["preferred_kind"] is not None else None
                ),
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, ArbitrationError):
                raise
            raise ArbitrationError("invalid serialized tendency conflict rule") from exc


@dataclass(frozen=True, slots=True)
class ArbitrationPolicy:
    """Versioned arbitration policy supplied explicitly by the Host/application."""

    policy_id: str
    version: str
    conflicts: tuple[TendencyConflictRule, ...]
    max_selected: int = MAX_MOTIVATION_PROPOSALS

    def __post_init__(self) -> None:
        object.__setattr__(self, "policy_id", _safe_id(self.policy_id, "policy_id"))
        object.__setattr__(self, "version", _safe_id(self.version, "version"))
        conflicts = tuple(self.conflicts)
        if len(conflicts) > MAX_CONFLICT_RULES:
            raise ArbitrationError(f"too many conflict rules; maximum is {MAX_CONFLICT_RULES}")
        if any(not isinstance(item, TendencyConflictRule) for item in conflicts):
            raise TypeError("conflicts must contain TendencyConflictRule objects")
        ids = [item.conflict_id for item in conflicts]
        if len(ids) != len(set(ids)):
            raise ArbitrationError("conflict rule IDs must be unique")
        pairs = [item.pair_key() for item in conflicts]
        if len(pairs) != len(set(pairs)):
            raise ArbitrationError("only one conflict rule may exist for a pair of kinds")
        if isinstance(self.max_selected, bool) or not isinstance(self.max_selected, int):
            raise ArbitrationError("max_selected must be an integer")
        if not 1 <= self.max_selected <= MAX_MOTIVATION_PROPOSALS:
            raise ArbitrationError(
                f"max_selected must be within [1, {MAX_MOTIVATION_PROPOSALS}]"
            )
        object.__setattr__(self, "conflicts", conflicts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "version": self.version,
            "conflicts": [item.to_dict() for item in self.conflicts],
            "max_selected": self.max_selected,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "ArbitrationPolicy":
        fields = {"policy_id", "version", "conflicts", "max_selected"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise ArbitrationError("ArbitrationPolicy has missing or unexpected fields")
        if not isinstance(payload["conflicts"], (tuple, list)):
            raise ArbitrationError("conflicts must be a JSON array")
        try:
            return cls(
                policy_id=payload["policy_id"],
                version=payload["version"],
                conflicts=tuple(TendencyConflictRule.from_dict(item) for item in payload["conflicts"]),
                max_selected=payload["max_selected"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, ArbitrationError):
                raise
            raise ArbitrationError("invalid serialized arbitration policy") from exc


@dataclass(frozen=True, slots=True)
class SuppressedTendency:
    """Explains why one valid tendency was not selected."""

    tendency_id: str
    winner_tendency_id: str | None
    reason: SuppressionReason
    conflict_id: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "tendency_id", _safe_id(self.tendency_id, "tendency_id"))
        if self.winner_tendency_id is not None:
            object.__setattr__(
                self, "winner_tendency_id",
                _safe_id(self.winner_tendency_id, "winner_tendency_id"),
            )
        if not isinstance(self.reason, SuppressionReason):
            raise ArbitrationError("reason must be a SuppressionReason")
        if self.conflict_id is not None:
            object.__setattr__(self, "conflict_id", _safe_id(self.conflict_id, "conflict_id"))


@dataclass(frozen=True, slots=True)
class ArbitrationResult:
    """Selected, suppressed and expired proposals for one motivation run."""

    policy_id: str
    policy_version: str
    episode_id: str
    event_id: str
    appraisal_profile_id: str
    evaluated_at: datetime
    selected: tuple[MotivationalTendency, ...]
    suppressed: tuple[SuppressedTendency, ...]
    expired_tendency_ids: tuple[str, ...]
    algorithm_version: str = ARBITRATION_ALGORITHM_VERSION

    def __post_init__(self) -> None:
        for name in ("policy_id", "policy_version", "episode_id", "event_id", "appraisal_profile_id", "algorithm_version"):
            object.__setattr__(self, name, _safe_id(getattr(self, name), name))
        moment = _utc(self.evaluated_at, "evaluated_at")
        object.__setattr__(self, "evaluated_at", moment)
        selected = tuple(self.selected)
        suppressed = tuple(self.suppressed)
        expired = tuple(_safe_id(item, "expired_tendency_id") for item in self.expired_tendency_ids)
        if any(not isinstance(item, MotivationalTendency) for item in selected):
            raise TypeError("selected must contain MotivationalTendency objects")
        if any(not isinstance(item, SuppressedTendency) for item in suppressed):
            raise TypeError("suppressed must contain SuppressedTendency objects")
        all_ids = [item.tendency_id for item in selected]
        all_ids.extend(item.tendency_id for item in suppressed)
        all_ids.extend(expired)
        if len(all_ids) != len(set(all_ids)):
            raise ArbitrationError("a tendency may appear in only one result category")
        for item in selected:
            if (
                item.episode_id != self.episode_id
                or item.event_id != self.event_id
                or item.appraisal_profile_id != self.appraisal_profile_id
                or not item.is_valid_at(moment)
            ):
                raise ArbitrationError("selected tendency lineage/time does not match result")
        object.__setattr__(self, "selected", selected)
        object.__setattr__(self, "suppressed", suppressed)
        object.__setattr__(self, "expired_tendency_ids", expired)


class TendencyArbitrator:
    """Apply an explicit conflict policy to one MotivationRunResult.

    The arbitrator only selects typed proposals. It does not plan, authorize,
    schedule or execute operations. The Host may ignore the entire result.
    """

    def __init__(self, policy: ArbitrationPolicy) -> None:
        if not isinstance(policy, ArbitrationPolicy):
            raise TypeError("policy must be an ArbitrationPolicy")
        self._policy = policy
        self._conflicts = {item.pair_key(): item for item in policy.conflicts}

    @property
    def policy(self) -> ArbitrationPolicy:
        return self._policy

    def arbitrate(
        self,
        run: MotivationRunResult,
        *,
        evaluated_at: datetime,
    ) -> ArbitrationResult:
        if not isinstance(run, MotivationRunResult):
            raise TypeError("run must be a MotivationRunResult")
        moment = _utc(evaluated_at, "evaluated_at")
        if moment < run.evaluated_at:
            raise ArbitrationError("arbitration timestamp cannot predate motivation evaluation")

        active: list[MotivationalTendency] = []
        expired: list[str] = []
        for tendency in run.proposals:
            if tendency.is_valid_at(moment):
                active.append(tendency)
            else:
                expired.append(tendency.tendency_id)

        active.sort(key=lambda item: (-item.priority, -item.urgency, item.tendency_id))
        selected: list[MotivationalTendency] = []
        suppressed: list[SuppressedTendency] = []

        for candidate in active:
            conflicts: list[tuple[MotivationalTendency, TendencyConflictRule]] = []
            for incumbent in selected:
                conflict = self._conflicts.get(frozenset((candidate.kind, incumbent.kind)))
                if conflict is not None:
                    conflicts.append((incumbent, conflict))

            if not conflicts:
                if len(selected) < self._policy.max_selected:
                    selected.append(candidate)
                else:
                    suppressed.append(
                        SuppressedTendency(
                            candidate.tendency_id,
                            None,
                            SuppressionReason.CAPACITY_LIMIT,
                        )
                    )
                continue

            preferred_blockers = [
                (incumbent, conflict)
                for incumbent, conflict in conflicts
                if conflict.preferred_kind is incumbent.kind
            ]
            if preferred_blockers:
                blocker, conflict = preferred_blockers[0]
                suppressed.append(
                    SuppressedTendency(
                        candidate.tendency_id,
                        blocker.tendency_id,
                        SuppressionReason.PREFERRED_KIND,
                        conflict.conflict_id,
                    )
                )
                continue

            candidate_preferred = all(
                conflict.preferred_kind is candidate.kind
                for _, conflict in conflicts
                if conflict.preferred_kind is not None
            )
            explicit_preferences = any(
                conflict.preferred_kind is not None for _, conflict in conflicts
            )

            if candidate_preferred and explicit_preferences:
                for incumbent, conflict in conflicts:
                    selected.remove(incumbent)
                    suppressed.append(
                        SuppressedTendency(
                            incumbent.tendency_id,
                            candidate.tendency_id,
                            SuppressionReason.PREFERRED_KIND,
                            conflict.conflict_id,
                        )
                    )
                if len(selected) < self._policy.max_selected:
                    selected.append(candidate)
                else:
                    suppressed.append(
                        SuppressedTendency(
                            candidate.tendency_id,
                            None,
                            SuppressionReason.CAPACITY_LIMIT,
                        )
                    )
                continue

            incumbent, conflict = conflicts[0]
            suppressed.append(
                SuppressedTendency(
                    candidate.tendency_id,
                    incumbent.tendency_id,
                    SuppressionReason.PRIORITY,
                    conflict.conflict_id,
                )
            )

        selected.sort(key=lambda item: (-item.priority, -item.urgency, item.tendency_id))
        return ArbitrationResult(
            policy_id=self._policy.policy_id,
            policy_version=self._policy.version,
            episode_id=run.episode_id,
            event_id=run.event_id,
            appraisal_profile_id=run.appraisal_profile_id,
            evaluated_at=moment,
            selected=tuple(selected),
            suppressed=tuple(suppressed),
            expired_tendency_ids=tuple(expired),
        )
