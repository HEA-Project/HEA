"""Bounded, encrypted, opt-in persistence for selected EFES states.

The adapter reuses the project's encrypted memory store (AES-256-GCM,
Argon2id and SQLite transactions). It does not create another cryptographic
subsystem and it never stores reviewer bearer credentials.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
import json
import math
from threading import RLock
from typing import Any

from hea.memory import (
    EncryptedMemoryStore,
    MemoryIntegrityError,
    MemoryKind,
    MemoryRecord,
    MemoryStoreError,
)

from .core.affect import CoreAffectState
from .core.episodes import EpisodeError
from .core.graph import EmotionGraph, EmotionGraphError
from .core.mood import MoodDynamicsError, MoodState
from .core.proposals import (
    ProposalInboxError,
    ProposalInboxSnapshot,
)
from .core.sentiment import (
    SentimentDispositionError,
    SentimentDispositionSnapshot,
)
from .core.representation import (
    AffectiveRepresentation,
    AffectiveRepresentationError,
)
from .core.regulation import RegulationRunResult, RegulationError
from .core.needs import OperationalNeedRunResult, OperationalNeedError
from .engine import AffectSnapshot, EFESValidationError


PERSISTENCE_SCHEMA_VERSION = 1
PERSISTENCE_ALGORITHM_VERSION = "efes-state-persistence-v1"
STATE_SCHEMA_VERSION = 1
LEGACY_AFFECT_SOURCE = "hea.efes.state.v1"
SOURCE_PREFIX = "hea.efes.state.persistence.v1:"
_MAX_RECORDS_PER_KIND = 1
_MAX_RETENTION_SECONDS = 31_536_000.0
_MIN_RETENTION_SECONDS = 60.0
_MAX_STATE_BYTES = 1_048_576
_MIN_STATE_BYTES = 1_024


class EFESStatePersistenceError(RuntimeError):
    """Base class for encrypted EFES state persistence failures."""


class EFESStatePersistenceConfigurationError(
    EFESStatePersistenceError, ValueError
):
    """Raised when the explicit persistence policy is malformed."""


class EFESStatePersistenceNotAllowedError(EFESStatePersistenceError):
    """Raised when a state kind is not in the explicit allowlist."""


class EFESStatePersistenceCompatibilityError(EFESStatePersistenceError):
    """Raised for unsupported envelope or state schema versions."""


class EFESStatePersistenceIntegrityError(EFESStatePersistenceError):
    """Raised when stored data fails authentication or validation."""


class EFESStateKind(str, Enum):
    """Exhaustive allowlist of EFES state families that may be persisted."""

    LEGACY_AFFECT = "legacy_affect"
    CORE_AFFECT = "core_affect"
    MOOD = "mood"
    EMOTION_GRAPH = "emotion_graph"
    PROPOSAL_INBOX = "proposal_inbox"
    SENTIMENT_DISPOSITIONS = "sentiment_dispositions"
    AFFECTIVE_REPRESENTATION = "affective_representation"
    REGULATION_RESULT = "regulation_result"
    OPERATIONAL_NEEDS = "operational_needs"


@dataclass(frozen=True, slots=True)
class EFESStatePersistenceConfig:
    """Explicit allowlist, retention and size policy.

    Constructing an adapter with a non-empty allowlist is itself an explicit
    opt-in. The Host/Runtime never creates one implicitly.
    """

    allowed_kinds: tuple[EFESStateKind, ...]
    retention_seconds: float = 86_400.0
    max_state_bytes: int = 262_144

    def __post_init__(self) -> None:
        kinds = self.allowed_kinds
        if not isinstance(kinds, (tuple, list)) or not kinds:
            raise EFESStatePersistenceConfigurationError(
                "allowed_kinds must be a non-empty sequence"
            )
        if any(not isinstance(kind, EFESStateKind) for kind in kinds):
            raise EFESStatePersistenceConfigurationError(
                "allowed_kinds must contain EFESStateKind values"
            )
        if len(kinds) != len(set(kinds)):
            raise EFESStatePersistenceConfigurationError(
                "allowed_kinds cannot contain duplicates"
            )
        object.__setattr__(
            self,
            "allowed_kinds",
            tuple(sorted(kinds, key=lambda item: item.value)),
        )
        if (
            isinstance(self.retention_seconds, bool)
            or not isinstance(self.retention_seconds, (int, float))
            or not math.isfinite(self.retention_seconds)
            or not _MIN_RETENTION_SECONDS
            <= self.retention_seconds
            <= _MAX_RETENTION_SECONDS
        ):
            raise EFESStatePersistenceConfigurationError(
                "retention_seconds must be between 60 and 31536000"
            )
        object.__setattr__(
            self, "retention_seconds", float(self.retention_seconds)
        )
        if (
            isinstance(self.max_state_bytes, bool)
            or not isinstance(self.max_state_bytes, int)
            or not _MIN_STATE_BYTES <= self.max_state_bytes <= _MAX_STATE_BYTES
        ):
            raise EFESStatePersistenceConfigurationError(
                "max_state_bytes must be an integer from 1024 to 1048576"
            )

    def allows(self, kind: EFESStateKind) -> bool:
        return kind in self.allowed_kinds


@dataclass(frozen=True, slots=True)
class EFESStatePersistenceReceipt:
    """Metadata-only receipt for one committed encrypted state write."""

    kind: EFESStateKind
    record_id: str
    version: int
    saved_at: datetime
    expires_at: datetime


_STATE_TYPES: dict[EFESStateKind, type] = {
    EFESStateKind.LEGACY_AFFECT: AffectSnapshot,
    EFESStateKind.CORE_AFFECT: CoreAffectState,
    EFESStateKind.MOOD: MoodState,
    EFESStateKind.EMOTION_GRAPH: EmotionGraph,
    EFESStateKind.PROPOSAL_INBOX: ProposalInboxSnapshot,
    EFESStateKind.SENTIMENT_DISPOSITIONS: SentimentDispositionSnapshot,
    EFESStateKind.AFFECTIVE_REPRESENTATION: AffectiveRepresentation,
    EFESStateKind.REGULATION_RESULT: RegulationRunResult,
    EFESStateKind.OPERATIONAL_NEEDS: OperationalNeedRunResult,
}


def _state_source(kind: EFESStateKind) -> str:
    return f"{SOURCE_PREFIX}{kind.value}"


def _state_tags(kind: EFESStateKind) -> tuple[str, ...]:
    return (
        "efes",
        "state",
        kind.value,
        f"schema-{STATE_SCHEMA_VERSION}",
    )


def _serialize_state(kind: EFESStateKind, state: object) -> dict[str, Any]:
    expected = _STATE_TYPES[kind]
    if not isinstance(state, expected):
        raise TypeError(
            f"{kind.value} state must be a {expected.__name__} instance"
        )
    if kind is EFESStateKind.LEGACY_AFFECT:
        assert isinstance(state, AffectSnapshot)
        return state.to_payload()
    if kind is EFESStateKind.CORE_AFFECT:
        assert isinstance(state, CoreAffectState)
        return state.to_dict()
    if kind is EFESStateKind.MOOD:
        assert isinstance(state, MoodState)
        return state.to_dict()
    if kind is EFESStateKind.EMOTION_GRAPH:
        assert isinstance(state, EmotionGraph)
        return state.to_dict()
    if kind is EFESStateKind.PROPOSAL_INBOX:
        assert isinstance(state, ProposalInboxSnapshot)
        return state.to_dict()
    if kind is EFESStateKind.SENTIMENT_DISPOSITIONS:
        assert isinstance(state, SentimentDispositionSnapshot)
        return state.to_dict()
    if kind is EFESStateKind.AFFECTIVE_REPRESENTATION:
        assert isinstance(state, AffectiveRepresentation)
        return state.to_dict()
    if kind is EFESStateKind.REGULATION_RESULT:
        assert isinstance(state, RegulationRunResult)
        return state.to_dict()
    assert isinstance(state, OperationalNeedRunResult)
    return state.to_dict()


def _deserialize_state(
    kind: EFESStateKind, payload: object
) -> object:
    if not isinstance(payload, Mapping):
        raise EFESStatePersistenceIntegrityError(
            "persisted EFES state payload is not an object"
        )
    schema_version = payload.get("schema_version")
    if (
        isinstance(schema_version, bool)
        or schema_version != STATE_SCHEMA_VERSION
    ):
        raise EFESStatePersistenceCompatibilityError(
            "persisted EFES state uses an unsupported schema version"
        )
    try:
        if kind is EFESStateKind.LEGACY_AFFECT:
            return AffectSnapshot.from_payload(payload)
        if kind is EFESStateKind.CORE_AFFECT:
            return CoreAffectState.from_dict(payload)
        if kind is EFESStateKind.MOOD:
            return MoodState.from_dict(payload)
        if kind is EFESStateKind.EMOTION_GRAPH:
            return EmotionGraph.from_dict(payload)
        if kind is EFESStateKind.PROPOSAL_INBOX:
            return ProposalInboxSnapshot.from_dict(payload)
        if kind is EFESStateKind.SENTIMENT_DISPOSITIONS:
            return SentimentDispositionSnapshot.from_dict(payload)
        if kind is EFESStateKind.AFFECTIVE_REPRESENTATION:
            return AffectiveRepresentation.from_dict(payload)
        if kind is EFESStateKind.REGULATION_RESULT:
            return RegulationRunResult.from_dict(payload)
        return OperationalNeedRunResult.from_dict(payload)
    except EFESStatePersistenceCompatibilityError:
        raise
    except (
        EFESValidationError,
        EpisodeError,
        EmotionGraphError,
        MoodDynamicsError,
        ProposalInboxError,
        SentimentDispositionError,
        AffectiveRepresentationError,
        RegulationError,
        OperationalNeedError,
        TypeError,
        ValueError,
    ) as exc:
        raise EFESStatePersistenceIntegrityError(
            "persisted EFES state failed validation"
        ) from exc


class EFESStatePersistence:
    """Persist at most one encrypted snapshot for each allowlisted state kind.

    One logical record per kind keeps retention, deletion and recovery simple
    and bounded. Writes commit through the memory store's SQLite transaction
    before a success receipt is returned. AES-GCM authentication, the envelope
    schema and each state's own validation provide integrity checking.
    """

    def __init__(
        self,
        store: EncryptedMemoryStore,
        config: EFESStatePersistenceConfig,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(store, EncryptedMemoryStore):
            raise TypeError("store must be an EncryptedMemoryStore")
        if not isinstance(config, EFESStatePersistenceConfig):
            raise TypeError("config must be an EFESStatePersistenceConfig")
        if clock is not None and not callable(clock):
            raise TypeError("clock must be callable")
        self._store = store
        self._config = config
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._lock = RLock()

    @property
    def config(self) -> EFESStatePersistenceConfig:
        return self._config

    @property
    def allowed_kinds(self) -> tuple[EFESStateKind, ...]:
        return self._config.allowed_kinds

    def allows(self, kind: EFESStateKind) -> bool:
        return self._config.allows(kind)

    def save(
        self,
        kind: EFESStateKind,
        state: object,
    ) -> EFESStatePersistenceReceipt:
        self._require_allowed(kind)
        with self._lock:
            existing = self._require_single_record(kind)
            if existing is not None:
                # Never overwrite an unrecognized newer format or malformed
                # record silently; compatibility must be resolved explicitly.
                existing_envelope = self._decode_record(kind, existing)
                _deserialize_state(kind, existing_envelope["state"])
            saved_at = self._now()
            expires_at = saved_at + timedelta(
                seconds=self._config.retention_seconds
            )
            try:
                state_payload = _serialize_state(kind, state)
            except TypeError:
                raise
            envelope = {
                "schema_version": PERSISTENCE_SCHEMA_VERSION,
                "kind": kind.value,
                "saved_at": saved_at.isoformat(),
                "expires_at": expires_at.isoformat(),
                "state": state_payload,
            }
            content = json.dumps(
                envelope,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )
            if len(content.encode("utf-8")) > self._config.max_state_bytes:
                raise EFESStatePersistenceError(
                    "serialized EFES state exceeds the configured size limit"
                )
            # Keep a pre-release P10 record ID when one already exists.
            # First writes use a keyed stable ID so concurrent adapters converge
            # on the same logical record even when their initial reads race.
            record_id = (
                existing.record_id
                if existing is not None
                else self._store.derive_record_id(
                    f"{PERSISTENCE_ALGORITHM_VERSION}:{kind.value}"
                )
            )
            try:
                record = self._store.upsert(
                    record_id,
                    MemoryKind.EPISODIC,
                    content,
                    source=_state_source(kind),
                    confidence=1.0,
                    importance=0.1,
                    sensitivity="PRIVATE",
                    tags=_state_tags(kind),
                )
            except MemoryIntegrityError as exc:
                raise EFESStatePersistenceIntegrityError(
                    "stable encrypted EFES state identity failed validation"
                ) from exc
            except MemoryStoreError as exc:
                raise EFESStatePersistenceError(
                    "could not commit encrypted EFES state"
                ) from exc
            return EFESStatePersistenceReceipt(
                kind=kind,
                record_id=record.record_id,
                version=record.version,
                saved_at=saved_at,
                expires_at=expires_at,
            )

    def load(self, kind: EFESStateKind) -> object | None:
        self._require_allowed(kind)
        with self._lock:
            record = self._require_single_record(kind)
            if record is None:
                return None
            envelope = self._decode_record(kind, record)
            if self._expired(envelope["expires_at"], now=self._now()):
                try:
                    self._store.forget(record.record_id)
                except MemoryStoreError as exc:
                    raise EFESStatePersistenceError(
                        "could not remove expired encrypted EFES state"
                    ) from exc
                return None
            return _deserialize_state(kind, envelope["state"])

    def delete(self, kind: EFESStateKind) -> bool:
        self._require_allowed(kind)
        with self._lock:
            record = self._require_single_record(kind)
            if record is None:
                return False
            try:
                removed = self._store.forget(record.record_id)
            except MemoryStoreError as exc:
                raise EFESStatePersistenceError(
                    "could not delete encrypted EFES state"
                ) from exc
            return removed > 0

    def purge_expired(self) -> tuple[EFESStateKind, ...]:
        now = self._now()
        expired: list[EFESStateKind] = []
        with self._lock:
            for kind in self._config.allowed_kinds:
                record = self._require_single_record(kind)
                if record is None:
                    continue
                envelope = self._decode_record(kind, record)
                if self._expired(envelope["expires_at"], now=now):
                    try:
                        self._store.forget(record.record_id)
                    except MemoryStoreError as exc:
                        raise EFESStatePersistenceError(
                            "could not purge expired encrypted EFES state"
                        ) from exc
                    expired.append(kind)
        return tuple(expired)

    def migrate_legacy_affect(self) -> EFESStatePersistenceReceipt | None:
        """Explicitly copy the legacy affect-v1 record into the new envelope.

        The legacy record is left untouched so existing ``efes-affect-v1``
        readers keep working. No migration runs automatically.
        """
        self._require_allowed(EFESStateKind.LEGACY_AFFECT)
        with self._lock:
            try:
                records = self._store.list_records(
                    kind=MemoryKind.EPISODIC,
                    query=LEGACY_AFFECT_SOURCE,
                    limit=100,
                )
            except MemoryStoreError as exc:
                raise EFESStatePersistenceError(
                    "could not read legacy EFES state"
                ) from exc
            legacy = tuple(
                record
                for record in records
                if record.source == LEGACY_AFFECT_SOURCE
                and record.sensitivity == "INTERNAL"
            )
            if not legacy:
                return None
            try:
                payload = json.loads(legacy[0].content)
                snapshot = AffectSnapshot.from_payload(payload)
            except (json.JSONDecodeError, EFESValidationError, TypeError, ValueError) as exc:
                raise EFESStatePersistenceIntegrityError(
                    "legacy EFES affect state is malformed"
                ) from exc
            return self.save(EFESStateKind.LEGACY_AFFECT, snapshot)

    def _require_allowed(self, kind: EFESStateKind) -> None:
        if not isinstance(kind, EFESStateKind):
            raise TypeError("kind must be an EFESStateKind")
        if not self._config.allows(kind):
            raise EFESStatePersistenceNotAllowedError(
                f"{kind.value} is not in the persistence allowlist"
            )

    def _require_single_record(
        self, kind: EFESStateKind
    ) -> MemoryRecord | None:
        source = _state_source(kind)
        try:
            records = self._store.list_records(
                kind=MemoryKind.EPISODIC,
                query=source,
                limit=100,
            )
        except MemoryIntegrityError as exc:
            raise EFESStatePersistenceIntegrityError(
                "encrypted EFES state failed authentication"
            ) from exc
        except MemoryStoreError as exc:
            raise EFESStatePersistenceError(
                "could not locate encrypted EFES state"
            ) from exc
        matches = tuple(
            record
            for record in records
            if record.source == source and record.sensitivity == "PRIVATE"
        )
        if len(matches) > _MAX_RECORDS_PER_KIND:
            raise EFESStatePersistenceIntegrityError(
                "multiple encrypted records exist for one EFES state kind"
            )
        return matches[0] if matches else None

    def _decode_record(
        self, kind: EFESStateKind, record: MemoryRecord
    ) -> dict[str, Any]:
        try:
            payload = json.loads(record.content)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise EFESStatePersistenceIntegrityError(
                "encrypted EFES envelope is not valid JSON"
            ) from exc
        fields = {
            "schema_version", "kind", "saved_at", "expires_at", "state",
        }
        if not isinstance(payload, dict) or set(payload) != fields:
            raise EFESStatePersistenceIntegrityError(
                "encrypted EFES envelope has invalid fields"
            )
        schema_version = payload["schema_version"]
        if (
            isinstance(schema_version, bool)
            or schema_version != PERSISTENCE_SCHEMA_VERSION
        ):
            raise EFESStatePersistenceCompatibilityError(
                "encrypted EFES envelope uses an unsupported schema version"
            )
        if payload["kind"] != kind.value:
            raise EFESStatePersistenceIntegrityError(
                "encrypted EFES envelope kind does not match its record"
            )
        decoded_timestamps: dict[str, datetime] = {}
        for name in ("saved_at", "expires_at"):
            value = payload[name]
            if not isinstance(value, str):
                raise EFESStatePersistenceIntegrityError(
                    "encrypted EFES envelope has invalid timestamps"
                )
            try:
                parsed = datetime.fromisoformat(value)
            except ValueError as exc:
                raise EFESStatePersistenceIntegrityError(
                    "encrypted EFES envelope has invalid timestamps"
                ) from exc
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                raise EFESStatePersistenceIntegrityError(
                    "encrypted EFES envelope timestamps must be timezone-aware"
                )
            decoded_timestamps[name] = parsed.astimezone(timezone.utc)
        if decoded_timestamps["expires_at"] <= decoded_timestamps["saved_at"]:
            raise EFESStatePersistenceIntegrityError(
                "encrypted EFES envelope expiry must follow its save time"
            )
        return payload

    @staticmethod
    def _expired(value: str, *, now: datetime) -> bool:
        expires_at = datetime.fromisoformat(value)
        return now >= expires_at.astimezone(timezone.utc)

    def _now(self) -> datetime:
        value = self._clock()
        if (
            not isinstance(value, datetime)
            or value.tzinfo is None
            or value.utcoffset() is None
        ):
            raise EFESStatePersistenceError(
                "persistence clock must return a timezone-aware datetime"
            )
        return value.astimezone(timezone.utc)
