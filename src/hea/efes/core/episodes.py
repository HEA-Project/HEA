"""Immutable functional emotion-episode snapshots and lifecycle transitions.

An EmotionEpisode is a computational record assembled from an appraisal result.
It is not a report or proof of subjective emotional experience.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from enum import Enum
import json
import math
import re
from types import MappingProxyType
from typing import Any
from uuid import uuid4

from .appraisal import AppraisalRunResult
from .contracts import EFESContractError, EvidenceStatus


_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
MAX_COMPONENT_VALUE_BYTES = 8_192
MAX_COMPONENT_DEPTH = 8
MAX_EPISODE_COMPONENTS = 64
MAX_EPISODE_TRANSITIONS = 32


class EpisodeError(ValueError):
    """Raised when an episode or its lifecycle history is invalid."""


class EpisodeState(str, Enum):
    ACTIVE = "active"
    RESOLVED = "resolved"
    SUPERSEDED = "superseded"


class EpisodeComponentKind(str, Enum):
    APPRAISAL = "appraisal"
    CORE_AFFECT = "core_affect"
    MOTIVATIONAL_TENDENCY = "motivational_tendency"
    EXPRESSION = "expression"
    CONTEXT = "context"
    REGULATION = "regulation"


def _safe_id(value: object, name: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise EpisodeError(f"{name} must be a safe identifier")
    return value


def _aware_utc(value: object, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise EpisodeError(f"{name} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


def _plain_json(value: Any, *, depth: int = 0) -> Any:
    if depth > MAX_COMPONENT_DEPTH:
        raise EpisodeError("component value exceeds maximum nesting depth")
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise EpisodeError("component numeric values must be finite")
        return value
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise EpisodeError("component object keys must be strings")
            result[key] = _plain_json(item, depth=depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [_plain_json(item, depth=depth + 1) for item in value]
    raise EpisodeError(f"unsupported component JSON type: {type(value).__name__}")


def _freeze_json(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze_json(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_json(item) for item in value)
    return value


def _thaw_json(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw_json(item) for item in value]
    return value


def _exact_fields(payload: object, expected: set[str], name: str) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping) or any(not isinstance(k, str) for k in payload):
        raise EpisodeError(f"{name} must be an object with string keys")
    if set(payload) != expected:
        raise EpisodeError(f"{name} has missing or unexpected fields")
    return payload


def _reference_list(values: object, name: str) -> tuple[str, ...]:
    if not isinstance(values, (tuple, list)):
        raise EpisodeError(f"{name} must be a sequence")
    result = tuple(_safe_id(value, name) for value in values)
    if len(result) != len(set(result)):
        raise EpisodeError(f"{name} cannot contain duplicates")
    return result


@dataclass(frozen=True, slots=True)
class EpisodeComponent:
    """One typed component snapshot belonging to an episode."""

    component_id: str
    kind: EpisodeComponentKind
    name: str
    source_ref: str
    value: Mapping[str, Any]
    status: EvidenceStatus
    confidence: float | None
    provenance: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "component_id", _safe_id(self.component_id, "component_id"))
        object.__setattr__(self, "source_ref", _safe_id(self.source_ref, "source_ref"))
        object.__setattr__(self, "name", _safe_id(self.name, "component name"))
        if not isinstance(self.kind, EpisodeComponentKind):
            raise EpisodeError("kind must be an EpisodeComponentKind")
        if not isinstance(self.status, EvidenceStatus):
            raise EpisodeError("status must be an EvidenceStatus")
        if self.confidence is not None:
            if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)):
                raise EpisodeError("confidence must be a finite number in [0, 1]")
            confidence = float(self.confidence)
            if not math.isfinite(confidence) or not 0.0 <= confidence <= 1.0:
                raise EpisodeError("confidence must be a finite number in [0, 1]")
            object.__setattr__(self, "confidence", confidence)
        if self.status is EvidenceStatus.UNKNOWN and self.confidence is not None:
            raise EpisodeError("UNKNOWN components cannot carry a confidence value")
        provenance = _reference_list(self.provenance, "provenance")
        object.__setattr__(self, "provenance", provenance)

        if not isinstance(self.value, Mapping):
            raise EpisodeError("component value must be a JSON object")
        plain = _plain_json(self.value)
        encoded = json.dumps(
            plain, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        if len(encoded) > MAX_COMPONENT_VALUE_BYTES:
            raise EpisodeError("component value exceeds 8192 bytes")
        object.__setattr__(self, "value", _freeze_json(plain))

    def to_dict(self) -> dict[str, Any]:
        return {
            "component_id": self.component_id,
            "kind": self.kind.value,
            "name": self.name,
            "source_ref": self.source_ref,
            "value": _thaw_json(self.value),
            "status": self.status.value,
            "confidence": self.confidence,
            "provenance": list(self.provenance),
        }

    @classmethod
    def from_dict(cls, payload: object) -> "EpisodeComponent":
        data = _exact_fields(
            payload,
            {
                "component_id", "kind", "name", "source_ref", "value",
                "status", "confidence", "provenance",
            },
            "EpisodeComponent",
        )
        try:
            kind = EpisodeComponentKind(data["kind"])
            status = EvidenceStatus(data["status"])
        except (TypeError, ValueError) as exc:
            raise EpisodeError("unsupported component kind or evidence status") from exc
        return cls(
            component_id=data["component_id"],
            kind=kind,
            name=data["name"],
            source_ref=data["source_ref"],
            value=data["value"],
            status=status,
            confidence=data["confidence"],
            provenance=_reference_list(data["provenance"], "provenance"),
        )


@dataclass(frozen=True, slots=True)
class EpisodeTransition:
    """Auditable state transition for one episode."""

    episode_id: str
    from_state: EpisodeState
    to_state: EpisodeState
    changed_at: datetime
    reason_code: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "episode_id", _safe_id(self.episode_id, "episode_id"))
        if not isinstance(self.from_state, EpisodeState) or not isinstance(self.to_state, EpisodeState):
            raise EpisodeError("transition states must be EpisodeState values")
        object.__setattr__(self, "changed_at", _aware_utc(self.changed_at, "changed_at"))
        object.__setattr__(self, "reason_code", _safe_id(self.reason_code, "reason_code"))
        if self.from_state is not EpisodeState.ACTIVE:
            raise EpisodeError("only ACTIVE episodes may transition")
        if self.to_state not in (EpisodeState.RESOLVED, EpisodeState.SUPERSEDED):
            raise EpisodeError("ACTIVE episodes may only become RESOLVED or SUPERSEDED")

    def to_dict(self) -> dict[str, Any]:
        return {
            "episode_id": self.episode_id,
            "from_state": self.from_state.value,
            "to_state": self.to_state.value,
            "changed_at": self.changed_at.isoformat(),
            "reason_code": self.reason_code,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "EpisodeTransition":
        data = _exact_fields(
            payload,
            {"episode_id", "from_state", "to_state", "changed_at", "reason_code"},
            "EpisodeTransition",
        )
        try:
            return cls(
                episode_id=data["episode_id"],
                from_state=EpisodeState(data["from_state"]),
                to_state=EpisodeState(data["to_state"]),
                changed_at=datetime.fromisoformat(data["changed_at"]),
                reason_code=data["reason_code"],
            )
        except (TypeError, ValueError) as exc:
            raise EpisodeError("invalid serialized episode transition") from exc


@dataclass(frozen=True, slots=True)
class EmotionEpisode:
    """Functional, immutable episode assembled from a versioned appraisal run."""

    episode_id: str
    event_id: str
    appraisal_profile_id: str
    appraisal_schema_id: str
    appraisal_schema_version: int
    components: tuple[EpisodeComponent, ...]
    created_at: datetime
    updated_at: datetime
    state: EpisodeState = EpisodeState.ACTIVE
    transitions: tuple[EpisodeTransition, ...] = ()
    schema_version: int = 1

    def __post_init__(self) -> None:
        for name in ("episode_id", "event_id", "appraisal_profile_id", "appraisal_schema_id"):
            object.__setattr__(self, name, _safe_id(getattr(self, name), name))
        for name in ("appraisal_schema_version", "schema_version"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise EpisodeError(f"{name} must be a positive integer")
        if not isinstance(self.state, EpisodeState):
            raise EpisodeError("state must be an EpisodeState")
        created_at = _aware_utc(self.created_at, "created_at")
        updated_at = _aware_utc(self.updated_at, "updated_at")
        if updated_at < created_at:
            raise EpisodeError("updated_at cannot be earlier than created_at")
        object.__setattr__(self, "created_at", created_at)
        object.__setattr__(self, "updated_at", updated_at)

        components = tuple(self.components)
        if not components or any(not isinstance(item, EpisodeComponent) for item in components):
            raise EpisodeError("an episode requires typed components")
        if len(components) > MAX_EPISODE_COMPONENTS:
            raise EpisodeError(f"episode cannot contain more than {MAX_EPISODE_COMPONENTS} components")
        ids = [item.component_id for item in components]
        if len(ids) != len(set(ids)):
            raise EpisodeError("component IDs must be unique within an episode")
        object.__setattr__(self, "components", components)

        transitions = tuple(self.transitions)
        if any(not isinstance(item, EpisodeTransition) for item in transitions):
            raise EpisodeError("transitions must contain EpisodeTransition objects")
        if len(transitions) > MAX_EPISODE_TRANSITIONS:
            raise EpisodeError(f"episode cannot contain more than {MAX_EPISODE_TRANSITIONS} transitions")
        current = EpisodeState.ACTIVE
        last_changed = created_at
        for transition in transitions:
            if transition.episode_id != self.episode_id:
                raise EpisodeError("transition episode_id does not match parent episode")
            if transition.from_state is not current:
                raise EpisodeError("episode transition history is not continuous")
            if transition.changed_at < last_changed:
                raise EpisodeError("episode transition timestamps must be monotonic")
            current = transition.to_state
            last_changed = transition.changed_at
        if current is not self.state:
            raise EpisodeError("episode state does not match transition history")
        if last_changed != updated_at:
            raise EpisodeError("updated_at must match the latest transition time")
        object.__setattr__(self, "transitions", transitions)

    def to_dict(self) -> dict[str, Any]:
        return {
            "episode_id": self.episode_id,
            "event_id": self.event_id,
            "appraisal_profile_id": self.appraisal_profile_id,
            "appraisal_schema_id": self.appraisal_schema_id,
            "appraisal_schema_version": self.appraisal_schema_version,
            "components": [item.to_dict() for item in self.components],
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "state": self.state.value,
            "transitions": [item.to_dict() for item in self.transitions],
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "EmotionEpisode":
        data = _exact_fields(
            payload,
            {
                "episode_id", "event_id", "appraisal_profile_id", "appraisal_schema_id",
                "appraisal_schema_version", "components", "created_at", "updated_at",
                "state", "transitions", "schema_version",
            },
            "EmotionEpisode",
        )
        if not isinstance(data["components"], (tuple, list)):
            raise EpisodeError("components must be a JSON array")
        if not isinstance(data["transitions"], (tuple, list)):
            raise EpisodeError("transitions must be a JSON array")
        try:
            return cls(
                episode_id=data["episode_id"],
                event_id=data["event_id"],
                appraisal_profile_id=data["appraisal_profile_id"],
                appraisal_schema_id=data["appraisal_schema_id"],
                appraisal_schema_version=data["appraisal_schema_version"],
                components=tuple(EpisodeComponent.from_dict(item) for item in data["components"]),
                created_at=datetime.fromisoformat(data["created_at"]),
                updated_at=datetime.fromisoformat(data["updated_at"]),
                state=EpisodeState(data["state"]),
                transitions=tuple(EpisodeTransition.from_dict(item) for item in data["transitions"]),
                schema_version=data["schema_version"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, EpisodeError):
                raise
            raise EpisodeError("invalid serialized emotion episode") from exc


def create_emotion_episode(
    appraisal_result: AppraisalRunResult,
    *,
    episode_id: str | None = None,
    created_at: datetime | None = None,
) -> EmotionEpisode:
    """Create a functional episode snapshot from an appraisal result."""
    if not isinstance(appraisal_result, AppraisalRunResult):
        raise TypeError("appraisal_result must be an AppraisalRunResult")
    profile = appraisal_result.profile
    timestamp = _aware_utc(created_at or profile.created_at, "created_at")
    components = tuple(
        EpisodeComponent(
            component_id=f"appraisal:{name}",
            kind=EpisodeComponentKind.APPRAISAL,
            name=name,
            source_ref=profile.profile_id,
            value=dimension.to_dict(),
            status=dimension.status,
            confidence=dimension.confidence,
            provenance=dimension.provenance,
        )
        for name, dimension in profile.dimensions.items()
    )
    return EmotionEpisode(
        episode_id=episode_id or f"episode:{uuid4()}",
        event_id=profile.event_id,
        appraisal_profile_id=profile.profile_id,
        appraisal_schema_id=appraisal_result.schema_id,
        appraisal_schema_version=appraisal_result.schema_version,
        components=components,
        created_at=timestamp,
        updated_at=timestamp,
    )


def transition_episode(
    episode: EmotionEpisode,
    to_state: EpisodeState,
    *,
    changed_at: datetime,
    reason_code: str,
) -> EmotionEpisode:
    """Return a new episode snapshot with one legal terminal transition."""
    if not isinstance(episode, EmotionEpisode):
        raise TypeError("episode must be an EmotionEpisode")
    if episode.state is not EpisodeState.ACTIVE:
        raise EpisodeError("terminal episodes cannot transition again")
    timestamp = _aware_utc(changed_at, "changed_at")
    if timestamp < episode.updated_at:
        raise EpisodeError("transition timestamp cannot move backwards")
    transition = EpisodeTransition(
        episode_id=episode.episode_id,
        from_state=episode.state,
        to_state=to_state,
        changed_at=timestamp,
        reason_code=reason_code,
    )
    return replace(
        episode,
        state=to_state,
        updated_at=timestamp,
        transitions=(*episode.transitions, transition),
    )
