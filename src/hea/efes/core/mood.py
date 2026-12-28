"""Configurable background-mood dynamics over explicit core-affect snapshots.

The first-order filter here is an engineering model for persistent background
state. Its time constants are configurable and are not human mood durations.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
import math
import re
from typing import Any
from uuid import uuid4

from .affect import AffectAxisKind, CoreAffectState
from .contracts import EvidenceStatus


_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
MOOD_ALGORITHM_VERSION = "efes-mood-dynamics-v1"
MAX_MOOD_SOURCE_EVENTS = 16


class MoodDynamicsError(ValueError):
    """Raised when a mood dynamics configuration or transition is invalid."""


def _safe_id(value: object, name: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise MoodDynamicsError(f"{name} must be a safe identifier")
    return value


def _number(value: object, name: str, minimum: float, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise MoodDynamicsError(f"{name} must be a finite number")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise MoodDynamicsError(f"{name} is outside the numeric range") from exc
    if not math.isfinite(result) or not minimum <= result <= maximum:
        raise MoodDynamicsError(f"{name} must be finite and within [{minimum}, {maximum}]")
    return result


def _utc(value: object, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise MoodDynamicsError(f"{name} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class MoodDynamicsConfig:
    """Explicit numerical configuration; no biological default constants are assumed."""

    config_id: str
    version: str
    baseline_valence: float
    baseline_arousal: float
    valence_time_constant_seconds: float
    arousal_time_constant_seconds: float
    max_elapsed_seconds: float = 86_400.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "config_id", _safe_id(self.config_id, "config_id"))
        object.__setattr__(self, "version", _safe_id(self.version, "version"))
        object.__setattr__(
            self, "baseline_valence",
            _number(self.baseline_valence, "baseline_valence", -1.0, 1.0),
        )
        object.__setattr__(
            self, "baseline_arousal",
            _number(self.baseline_arousal, "baseline_arousal", 0.0, 1.0),
        )
        object.__setattr__(
            self, "valence_time_constant_seconds",
            _number(self.valence_time_constant_seconds, "valence_time_constant_seconds", 1e-9, 1e12),
        )
        object.__setattr__(
            self, "arousal_time_constant_seconds",
            _number(self.arousal_time_constant_seconds, "arousal_time_constant_seconds", 1e-9, 1e12),
        )
        object.__setattr__(
            self, "max_elapsed_seconds",
            _number(self.max_elapsed_seconds, "max_elapsed_seconds", 1e-9, 1e12),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "config_id": self.config_id,
            "version": self.version,
            "baseline_valence": self.baseline_valence,
            "baseline_arousal": self.baseline_arousal,
            "valence_time_constant_seconds": self.valence_time_constant_seconds,
            "arousal_time_constant_seconds": self.arousal_time_constant_seconds,
            "max_elapsed_seconds": self.max_elapsed_seconds,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "MoodDynamicsConfig":
        fields = {
            "config_id", "version", "baseline_valence", "baseline_arousal",
            "valence_time_constant_seconds", "arousal_time_constant_seconds",
            "max_elapsed_seconds",
        }
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise MoodDynamicsError("MoodDynamicsConfig has missing or unexpected fields")
        try:
            return cls(**dict(payload))
        except (TypeError, ValueError) as exc:
            if isinstance(exc, MoodDynamicsError):
                raise
            raise MoodDynamicsError("invalid serialized MoodDynamicsConfig") from exc


@dataclass(frozen=True, slots=True)
class MoodState:
    """Background dimensional state and its explicit configuration lineage."""

    mood_id: str
    config_id: str
    config_version: str
    valence: float
    arousal: float
    baseline_valence: float
    baseline_arousal: float
    updated_at: datetime
    revision: int
    source_event_ids: tuple[str, ...]
    algorithm_version: str = MOOD_ALGORITHM_VERSION
    schema_version: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "mood_id", _safe_id(self.mood_id, "mood_id"))
        object.__setattr__(self, "config_id", _safe_id(self.config_id, "config_id"))
        object.__setattr__(self, "config_version", _safe_id(self.config_version, "config_version"))
        object.__setattr__(self, "valence", _number(self.valence, "valence", -1.0, 1.0))
        object.__setattr__(self, "arousal", _number(self.arousal, "arousal", 0.0, 1.0))
        object.__setattr__(
            self, "baseline_valence",
            _number(self.baseline_valence, "baseline_valence", -1.0, 1.0),
        )
        object.__setattr__(
            self, "baseline_arousal",
            _number(self.baseline_arousal, "baseline_arousal", 0.0, 1.0),
        )
        object.__setattr__(self, "updated_at", _utc(self.updated_at, "updated_at"))
        if isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1:
            raise MoodDynamicsError("revision must be a positive integer")
        if not isinstance(self.source_event_ids, (tuple, list)):
            raise MoodDynamicsError("source_event_ids must be a sequence")
        refs = tuple(_safe_id(item, "source_event_id") for item in self.source_event_ids)
        if len(refs) > MAX_MOOD_SOURCE_EVENTS or len(refs) != len(set(refs)):
            raise MoodDynamicsError("source_event_ids must be unique and bounded")
        object.__setattr__(self, "source_event_ids", refs)
        if self.algorithm_version != MOOD_ALGORITHM_VERSION:
            raise MoodDynamicsError("unsupported mood algorithm version")
        if isinstance(self.schema_version, bool) or not isinstance(self.schema_version, int) or self.schema_version != 1:
            raise MoodDynamicsError("unsupported mood state schema version")

    def to_dict(self) -> dict[str, Any]:
        return {
            "mood_id": self.mood_id,
            "config_id": self.config_id,
            "config_version": self.config_version,
            "valence": self.valence,
            "arousal": self.arousal,
            "baseline_valence": self.baseline_valence,
            "baseline_arousal": self.baseline_arousal,
            "updated_at": self.updated_at.isoformat(),
            "revision": self.revision,
            "source_event_ids": list(self.source_event_ids),
            "algorithm_version": self.algorithm_version,
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "MoodState":
        fields = {
            "mood_id", "config_id", "config_version", "valence", "arousal",
            "baseline_valence", "baseline_arousal", "updated_at", "revision",
            "source_event_ids", "algorithm_version", "schema_version",
        }
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise MoodDynamicsError("MoodState has missing or unexpected fields")
        if not isinstance(payload["source_event_ids"], (tuple, list)):
            raise MoodDynamicsError("source_event_ids must be a JSON array")
        try:
            return cls(
                mood_id=payload["mood_id"],
                config_id=payload["config_id"],
                config_version=payload["config_version"],
                valence=payload["valence"],
                arousal=payload["arousal"],
                baseline_valence=payload["baseline_valence"],
                baseline_arousal=payload["baseline_arousal"],
                updated_at=datetime.fromisoformat(payload["updated_at"]),
                revision=payload["revision"],
                source_event_ids=tuple(payload["source_event_ids"]),
                algorithm_version=payload["algorithm_version"],
                schema_version=payload["schema_version"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, MoodDynamicsError):
                raise
            raise MoodDynamicsError("invalid serialized MoodState") from exc


@dataclass(frozen=True, slots=True)
class MoodUpdateResult:
    """One update plus the per-axis filter coefficients and skipped axes."""

    state: MoodState
    valence_alpha: float | None
    arousal_alpha: float | None
    updated_axes: tuple[AffectAxisKind, ...]
    skipped_unknown_axes: tuple[AffectAxisKind, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.state, MoodState):
            raise TypeError("state must be a MoodState")
        for name in ("valence_alpha", "arousal_alpha"):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, _number(value, name, 0.0, 1.0))
        updated = tuple(self.updated_axes)
        skipped = tuple(self.skipped_unknown_axes)
        if any(not isinstance(item, AffectAxisKind) for item in updated + skipped):
            raise MoodDynamicsError("axis lists must contain AffectAxisKind values")
        if set(updated) & set(skipped):
            raise MoodDynamicsError("an axis cannot be both updated and skipped")
        if (AffectAxisKind.VALENCE in updated) != (self.valence_alpha is not None):
            raise MoodDynamicsError("valence_alpha must match valence update status")
        if (AffectAxisKind.AROUSAL in updated) != (self.arousal_alpha is not None):
            raise MoodDynamicsError("arousal_alpha must match arousal update status")
        object.__setattr__(self, "updated_axes", updated)
        object.__setattr__(self, "skipped_unknown_axes", skipped)


class MoodDynamics:
    """Explicit caller-driven first-order background-state accumulator.

    It has no timer, background thread or biological interpretation. Callers
    supply observations and timestamps; the configured time constants define
    only this software model's response speed.
    """

    def __init__(self, config: MoodDynamicsConfig) -> None:
        if not isinstance(config, MoodDynamicsConfig):
            raise TypeError("config must be a MoodDynamicsConfig")
        self._config = config

    @property
    def config(self) -> MoodDynamicsConfig:
        return self._config

    def initialize(
        self,
        *,
        initialized_at: datetime,
        mood_id: str | None = None,
    ) -> MoodState:
        timestamp = _utc(initialized_at, "initialized_at")
        return MoodState(
            mood_id=mood_id or f"mood:{uuid4()}",
            config_id=self._config.config_id,
            config_version=self._config.version,
            valence=self._config.baseline_valence,
            arousal=self._config.baseline_arousal,
            baseline_valence=self._config.baseline_valence,
            baseline_arousal=self._config.baseline_arousal,
            updated_at=timestamp,
            revision=1,
            source_event_ids=(),
        )

    def update(
        self,
        state: MoodState,
        observation: CoreAffectState,
        *,
        updated_at: datetime,
    ) -> MoodUpdateResult:
        """Move each known mood axis toward its matching core-affect observation."""
        self._validate_state(state)
        if not isinstance(observation, CoreAffectState):
            raise TypeError("observation must be a CoreAffectState")
        timestamp, elapsed = self._elapsed(state, updated_at)
        if observation.observed_at <= state.updated_at:
            raise MoodDynamicsError("core-affect observation is stale relative to the current mood state")
        if observation.observed_at > timestamp:
            raise MoodDynamicsError("core-affect observation cannot be newer than the update timestamp")
        valence = state.valence
        arousal = state.arousal
        valence_alpha = None
        arousal_alpha = None
        updated_axes: list[AffectAxisKind] = []
        skipped: list[AffectAxisKind] = []

        if observation.valence.status is EvidenceStatus.UNKNOWN:
            skipped.append(AffectAxisKind.VALENCE)
        else:
            valence_alpha = self._alpha(
                elapsed, self._config.valence_time_constant_seconds
            )
            assert observation.valence.value is not None
            valence += valence_alpha * (observation.valence.value - valence)
            updated_axes.append(AffectAxisKind.VALENCE)

        if observation.arousal.status is EvidenceStatus.UNKNOWN:
            skipped.append(AffectAxisKind.AROUSAL)
        else:
            arousal_alpha = self._alpha(
                elapsed, self._config.arousal_time_constant_seconds
            )
            assert observation.arousal.value is not None
            arousal += arousal_alpha * (observation.arousal.value - arousal)
            updated_axes.append(AffectAxisKind.AROUSAL)

        if not updated_axes:
            return MoodUpdateResult(
                state=state,
                valence_alpha=None,
                arousal_alpha=None,
                updated_axes=(),
                skipped_unknown_axes=tuple(skipped),
            )

        source_ids = tuple(dict.fromkeys((*state.source_event_ids, observation.source_event_id)))
        source_ids = source_ids[-MAX_MOOD_SOURCE_EVENTS:]
        new_state = MoodState(
            mood_id=state.mood_id,
            config_id=state.config_id,
            config_version=state.config_version,
            valence=valence,
            arousal=arousal,
            baseline_valence=state.baseline_valence,
            baseline_arousal=state.baseline_arousal,
            updated_at=timestamp,
            revision=state.revision + 1,
            source_event_ids=source_ids,
        )
        return MoodUpdateResult(
            state=new_state,
            valence_alpha=valence_alpha,
            arousal_alpha=arousal_alpha,
            updated_axes=tuple(updated_axes),
            skipped_unknown_axes=tuple(skipped),
        )

    def decay(
        self,
        state: MoodState,
        *,
        updated_at: datetime,
    ) -> MoodUpdateResult:
        """Move the background state toward its configured baseline.

        This is an explicit operation; no autonomous timer or daemon is started.
        """
        self._validate_state(state)
        timestamp, elapsed = self._elapsed(state, updated_at)
        valence_alpha = self._alpha(
            elapsed, self._config.valence_time_constant_seconds
        )
        arousal_alpha = self._alpha(
            elapsed, self._config.arousal_time_constant_seconds
        )
        valence = state.valence + valence_alpha * (
            state.baseline_valence - state.valence
        )
        arousal = state.arousal + arousal_alpha * (
            state.baseline_arousal - state.arousal
        )
        new_state = MoodState(
            mood_id=state.mood_id,
            config_id=state.config_id,
            config_version=state.config_version,
            valence=valence,
            arousal=arousal,
            baseline_valence=state.baseline_valence,
            baseline_arousal=state.baseline_arousal,
            updated_at=timestamp,
            revision=state.revision + 1,
            source_event_ids=state.source_event_ids,
        )
        return MoodUpdateResult(
            state=new_state,
            valence_alpha=valence_alpha,
            arousal_alpha=arousal_alpha,
            updated_axes=(AffectAxisKind.VALENCE, AffectAxisKind.AROUSAL),
            skipped_unknown_axes=(),
        )

    def _validate_state(self, state: MoodState) -> None:
        if not isinstance(state, MoodState):
            raise TypeError("state must be a MoodState")
        if state.config_id != self._config.config_id or state.config_version != self._config.version:
            raise MoodDynamicsError("MoodState config lineage does not match this MoodDynamics instance")
        if (
            state.baseline_valence != self._config.baseline_valence
            or state.baseline_arousal != self._config.baseline_arousal
        ):
            raise MoodDynamicsError("MoodState baseline does not match its declared config")

    def _elapsed(self, state: MoodState, updated_at: datetime) -> tuple[datetime, float]:
        timestamp = _utc(updated_at, "updated_at")
        elapsed = (timestamp - state.updated_at).total_seconds()
        if not math.isfinite(elapsed) or elapsed <= 0.0:
            raise MoodDynamicsError("updated_at must be later than the previous state")
        if elapsed > self._config.max_elapsed_seconds:
            raise MoodDynamicsError("elapsed interval exceeds configured maximum")
        return timestamp, elapsed

    @staticmethod
    def _alpha(elapsed: float, time_constant: float) -> float:
        return -math.expm1(-elapsed / time_constant)
