"""Deterministic functional affect-state emulation for HEA.

This module computes bounded numerical state from explicit appraisal inputs.
It does not infer subjective experience and never controls permissions/actions.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import re
from threading import RLock
from typing import Protocol

from hea.memory import EncryptedMemoryStore, MemoryKind


ALGORITHM_VERSION = "efes-affect-v1"
_MEMORY_SOURCE = "hea.efes.state.v1"
_SAFE_LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class EFESError(RuntimeError):
    """Base class for EFES errors."""


class EFESValidationError(EFESError, ValueError):
    """Raised for invalid appraisal values or update intervals."""


class EFESPersistenceError(EFESError):
    """Raised when opted-in encrypted EFES state persistence fails."""


def _finite_number(value: object, name: str, minimum: float, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EFESValidationError(f"{name} must be a number")
    numeric = float(value)
    if not math.isfinite(numeric) or not minimum <= numeric <= maximum:
        raise EFESValidationError(f"{name} must be finite and within [{minimum}, {maximum}]")
    return numeric


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return min(maximum, max(minimum, value))


@dataclass(frozen=True, slots=True)
class AffectVector:
    """Bounded functional state: valence [-1,1], arousal [0,1], dominance [-1,1]."""

    valence: float = 0.0
    arousal: float = 0.1
    dominance: float = 0.0

    def __post_init__(self) -> None:
        for name, low, high in (
            ("valence", -1.0, 1.0),
            ("arousal", 0.0, 1.0),
            ("dominance", -1.0, 1.0),
        ):
            object.__setattr__(self, name, _finite_number(getattr(self, name), name, low, high))

    def to_dict(self) -> dict[str, float]:
        return {"valence": self.valence, "arousal": self.arousal, "dominance": self.dominance}

    @classmethod
    def from_dict(cls, value: object) -> "AffectVector":
        if not isinstance(value, dict) or set(value) != {"valence", "arousal", "dominance"}:
            raise EFESValidationError("Affect vector payload has invalid fields")
        return cls(**value)


@dataclass(frozen=True, slots=True)
class AppraisalInput:
    """Normalized, measurable inputs; raw user text is intentionally excluded."""

    event_id: str
    source: str
    relevance: float
    novelty: float
    goal_congruence: float
    controllability: float
    certainty: float
    prediction_error: float

    def __post_init__(self) -> None:
        for name, maximum in (("event_id", 128), ("source", 128)):
            value = getattr(self, name)
            if not isinstance(value, str) or not _SAFE_LABEL.fullmatch(value) or len(value) > maximum:
                raise EFESValidationError(f"{name} must be a safe identifier of at most {maximum} characters")
        for name, low, high in (
            ("relevance", 0.0, 1.0),
            ("novelty", 0.0, 1.0),
            ("goal_congruence", -1.0, 1.0),
            ("controllability", 0.0, 1.0),
            ("certainty", 0.0, 1.0),
            ("prediction_error", -1.0, 1.0),
        ):
            object.__setattr__(self, name, _finite_number(getattr(self, name), name, low, high))


@dataclass(frozen=True, slots=True)
class AppraisalResult:
    event_id: str
    target: AffectVector
    intensity: float
    algorithm_version: str = ALGORITHM_VERSION

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, str) or not _SAFE_LABEL.fullmatch(self.event_id):
            raise EFESValidationError("event_id must be a safe identifier")
        if not isinstance(self.target, AffectVector):
            raise EFESValidationError("target must be an AffectVector")
        object.__setattr__(self, "intensity", _finite_number(self.intensity, "intensity", 0.0, 1.0))
        if self.algorithm_version != ALGORITHM_VERSION:
            raise EFESValidationError("Unsupported EFES algorithm version")


def evaluate_appraisal(item: AppraisalInput) -> AppraisalResult:
    """Map explicit appraisal signals to a bounded target vector.

    These coefficients are engineering defaults for a prototype, not validated
    psychological constants. They are deterministic and versioned.
    """
    if not isinstance(item, AppraisalInput):
        raise TypeError("item must be an AppraisalInput")
    signed_signal = 0.65 * item.goal_congruence + 0.35 * item.prediction_error
    confidence_gate = 0.25 + 0.75 * item.certainty
    relevance_gate = 0.20 + 0.80 * item.relevance
    valence = _clamp(signed_signal * confidence_gate * relevance_gate, -1.0, 1.0)
    arousal = _clamp(
        0.45 * item.relevance + 0.30 * item.novelty + 0.25 * abs(item.prediction_error),
        0.0,
        1.0,
    )
    dominance = _clamp(
        0.65 * (2.0 * item.controllability - 1.0) + 0.35 * item.goal_congruence,
        -1.0,
        1.0,
    )
    target = AffectVector(valence=valence, arousal=arousal, dominance=dominance)
    intensity = max(abs(valence), arousal, abs(dominance))
    return AppraisalResult(event_id=item.event_id, target=target, intensity=intensity)


@dataclass(frozen=True, slots=True)
class AffectSnapshot:
    vector: AffectVector
    updated_at: str
    source_event_id: str
    algorithm_version: str = ALGORITHM_VERSION

    def __post_init__(self) -> None:
        if not isinstance(self.vector, AffectVector):
            raise EFESValidationError("vector must be an AffectVector")
        try:
            parsed = datetime.fromisoformat(self.updated_at)
        except (TypeError, ValueError) as exc:
            raise EFESValidationError("updated_at must be an ISO-8601 timestamp") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise EFESValidationError("updated_at must include a timezone")
        if not isinstance(self.source_event_id, str) or not _SAFE_LABEL.fullmatch(self.source_event_id):
            raise EFESValidationError("source_event_id must be a safe identifier")
        if self.algorithm_version != ALGORITHM_VERSION:
            raise EFESValidationError("Unsupported EFES algorithm version")

    def to_payload(self) -> dict[str, object]:
        return {
            "schema_version": 1,
            "algorithm_version": self.algorithm_version,
            "vector": self.vector.to_dict(),
            "updated_at": self.updated_at,
            "source_event_id": self.source_event_id,
        }

    @classmethod
    def from_payload(cls, value: object) -> "AffectSnapshot":
        expected = {"schema_version", "algorithm_version", "vector", "updated_at", "source_event_id"}
        if (not isinstance(value, dict) or set(value) != expected
                or isinstance(value.get("schema_version"), bool) or value.get("schema_version") != 1):
            raise EFESValidationError("EFES snapshot payload has an unsupported schema")
        if value.get("algorithm_version") != ALGORITHM_VERSION:
            raise EFESValidationError("EFES snapshot uses an unsupported algorithm version")
        return cls(
            vector=AffectVector.from_dict(value["vector"]),
            updated_at=value["updated_at"],
            source_event_id=value["source_event_id"],
            algorithm_version=value["algorithm_version"],
        )


class AffectPersistence(Protocol):
    def load_latest(self) -> AffectSnapshot | None: ...
    def save(self, snapshot: AffectSnapshot) -> None: ...


class EncryptedMemoryAffectPersistence:
    """Persist only numerical EFES snapshots in the encrypted memory store.

    The adapter maintains one record ID and version-updates it. It never stores
    the triggering user text, conversation transcript or raw event payload.
    """

    def __init__(self, store: EncryptedMemoryStore) -> None:
        if not isinstance(store, EncryptedMemoryStore):
            raise TypeError("store must be an EncryptedMemoryStore")
        self._store = store
        self._record_id: str | None = None
        self._lock = RLock()

    def load_latest(self) -> AffectSnapshot | None:
        with self._lock:
            try:
                records = self._store.list_records(
                    kind=MemoryKind.EPISODIC,
                    query=_MEMORY_SOURCE,
                    limit=10,
                )
                records = tuple(
                    record for record in records
                    if record.source == _MEMORY_SOURCE
                    and record.sensitivity == "INTERNAL"
                )
                if not records:
                    return None
                record = records[0]
                payload = json.loads(record.content)
                snapshot = AffectSnapshot.from_payload(payload)
                self._record_id = record.record_id
                return snapshot
            except Exception as exc:
                raise EFESPersistenceError(
                    "Could not load encrypted EFES state"
                ) from exc

    def save(self, snapshot: AffectSnapshot) -> None:
        if not isinstance(snapshot, AffectSnapshot):
            raise TypeError("snapshot must be an AffectSnapshot")
        content = json.dumps(
            snapshot.to_payload(),
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        with self._lock:
            try:
                if self._record_id is None:
                    records = self._store.list_records(
                        kind=MemoryKind.EPISODIC,
                        query=_MEMORY_SOURCE,
                        limit=10,
                    )
                    records = tuple(
                        record for record in records
                        if record.source == _MEMORY_SOURCE
                        and record.sensitivity == "INTERNAL"
                    )
                    if records:
                        # Preserve an ID created by releases before P11.
                        self._record_id = records[0].record_id
                if self._record_id is None:
                    # Independent adapters derive the same opaque ID so their
                    # first concurrent writes converge on one version history.
                    self._record_id = self._store.derive_record_id(
                        f"{ALGORITHM_VERSION}:{_MEMORY_SOURCE}"
                    )
                record = self._store.upsert(
                    self._record_id,
                    MemoryKind.EPISODIC,
                    content,
                    source=_MEMORY_SOURCE,
                    confidence=1.0,
                    importance=0.1,
                    sensitivity="INTERNAL",
                    tags=("efes", "affect-state", "version-1"),
                )
                self._record_id = record.record_id
            except Exception as exc:
                raise EFESPersistenceError(
                    "Could not save encrypted EFES state"
                ) from exc


class AffectEngine:
    """Bounded deterministic state updater with optional encrypted persistence."""

    def __init__(
        self,
        *,
        initial: AffectVector | None = None,
        baseline: AffectVector | None = None,
        response_tau_seconds: float = 8.0,
        baseline_tau_seconds: float = 300.0,
        persistence: AffectPersistence | None = None,
    ) -> None:
        if isinstance(response_tau_seconds, bool) or not isinstance(response_tau_seconds, (int, float)) or not math.isfinite(response_tau_seconds) or not 0.1 <= response_tau_seconds <= 3600:
            raise EFESValidationError("response_tau_seconds must be from 0.1 to 3600")
        if isinstance(baseline_tau_seconds, bool) or not isinstance(baseline_tau_seconds, (int, float)) or not math.isfinite(baseline_tau_seconds) or not 1.0 <= baseline_tau_seconds <= 86_400:
            raise EFESValidationError("baseline_tau_seconds must be from 1 to 86400")
        if baseline_tau_seconds <= response_tau_seconds:
            raise EFESValidationError("baseline_tau_seconds must exceed response_tau_seconds")
        if initial is not None and not isinstance(initial, AffectVector):
            raise TypeError("initial must be an AffectVector")
        if baseline is not None and not isinstance(baseline, AffectVector):
            raise TypeError("baseline must be an AffectVector")
        if persistence is not None and not all(callable(getattr(persistence, name, None)) for name in ("load_latest", "save")):
            raise TypeError("persistence must implement load_latest() and save()")
        self._baseline = baseline or AffectVector()
        self._response_tau = float(response_tau_seconds)
        self._baseline_tau = float(baseline_tau_seconds)
        self._persistence = persistence
        self._lock = RLock()
        try:
            restored = persistence.load_latest() if persistence is not None else None
        except EFESPersistenceError:
            raise
        except Exception as exc:
            raise EFESPersistenceError("Could not restore EFES state") from exc
        now = datetime.now(timezone.utc).isoformat()
        self._snapshot = restored or AffectSnapshot(
            vector=initial or self._baseline,
            updated_at=now,
            source_event_id="initial",
        )

    @property
    def snapshot(self) -> AffectSnapshot:
        with self._lock:
            return self._snapshot

    @property
    def baseline(self) -> AffectVector:
        return self._baseline

    def update(self, appraisal: AppraisalInput, *, elapsed_seconds: float = 1.0) -> AffectSnapshot:
        if isinstance(elapsed_seconds, bool) or not isinstance(elapsed_seconds, (int, float)) or not math.isfinite(elapsed_seconds) or not 0.0 < elapsed_seconds <= 86_400:
            raise EFESValidationError("elapsed_seconds must be finite and in (0, 86400]")
        result = evaluate_appraisal(appraisal)
        with self._lock:
            next_vector = self._advance(result.target, float(elapsed_seconds))
            candidate = AffectSnapshot(
                vector=next_vector,
                updated_at=datetime.now(timezone.utc).isoformat(),
                source_event_id=appraisal.event_id,
            )
            # Save before changing live state so a persistence failure is fail-closed.
            self._save_candidate(candidate)
            self._snapshot = candidate
            return candidate

    def decay(self, *, elapsed_seconds: float) -> AffectSnapshot:
        if isinstance(elapsed_seconds, bool) or not isinstance(elapsed_seconds, (int, float)) or not math.isfinite(elapsed_seconds) or not 0.0 < elapsed_seconds <= 86_400:
            raise EFESValidationError("elapsed_seconds must be finite and in (0, 86400]")
        with self._lock:
            next_vector = self._advance(self._baseline, float(elapsed_seconds))
            candidate = AffectSnapshot(
                vector=next_vector,
                updated_at=datetime.now(timezone.utc).isoformat(),
                source_event_id="baseline-decay",
            )
            self._save_candidate(candidate)
            self._snapshot = candidate
            return candidate

    def _save_candidate(self, candidate: AffectSnapshot) -> None:
        if self._persistence is None:
            return
        try:
            self._persistence.save(candidate)
        except EFESPersistenceError:
            raise
        except Exception as exc:
            raise EFESPersistenceError("Could not persist proposed EFES state") from exc

    def _advance(self, target: AffectVector, elapsed_seconds: float) -> AffectVector:
        response_alpha = 1.0 - math.exp(-elapsed_seconds / self._response_tau)
        baseline_beta = 1.0 - math.exp(-elapsed_seconds / self._baseline_tau)
        previous = self._snapshot.vector
        responded = AffectVector(
            valence=previous.valence + response_alpha * (target.valence - previous.valence),
            arousal=previous.arousal + response_alpha * (target.arousal - previous.arousal),
            dominance=previous.dominance + response_alpha * (target.dominance - previous.dominance),
        )
        return AffectVector(
            valence=responded.valence + baseline_beta * (self._baseline.valence - responded.valence),
            arousal=responded.arousal + baseline_beta * (self._baseline.arousal - responded.arousal),
            dominance=responded.dominance + baseline_beta * (self._baseline.dominance - responded.dominance),
        )
