"""Read-only, reference-based integrated affective representation for EFES.

The representation is a bounded software snapshot. It does not imply subjective
experience, infer user states, ingest raw text, or mutate its source modules.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
from hashlib import sha256
import json
import math
import re
from types import MappingProxyType
from typing import Any

from .affect import CoreAffectState
from .arbitration import ArbitrationResult
from .contracts import AppraisalProfile, EvidenceStatus
from .episodes import EmotionEpisode, EpisodeState
from .graph import EmotionGraph
from .mood import MoodState
from .motivation import MotivationalTendency
from .sentiment import SentimentDisposition, SentimentDispositionStatus
from .appraisal import AppraisalRunResult

AFFECTIVE_REPRESENTATION_SCHEMA_VERSION = 1
AFFECTIVE_REPRESENTATION_ID = "efes.affective_representation"
AFFECTIVE_REPRESENTATION_ALGORITHM_VERSION = "efes-affective-representation-v1"
MAX_REPRESENTATION_SOURCES = 512
MAX_REPRESENTATION_SUMMARY_BYTES = 262_144
_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class AffectiveRepresentationError(ValueError):
    """Base error for invalid representation inputs or snapshots."""


class RepresentationInputError(AffectiveRepresentationError):
    """Raised for invalid, inconsistent or future-dated source input."""


class RepresentationCompatibilityError(AffectiveRepresentationError):
    """Raised when a source schema cannot be represented safely."""


class RepresentationCapacityError(AffectiveRepresentationError):
    """Raised when representation bounds are exceeded."""


class RepresentationComponentKind(str, Enum):
    APPRAISAL = "appraisal"
    EPISODES = "episodes"
    EMOTION_GRAPH = "emotion_graph"
    CORE_AFFECT = "core_affect"
    MOOD = "mood"
    SENTIMENT_DISPOSITIONS = "sentiment_dispositions"
    MOTIVATIONAL_TENDENCIES = "motivational_tendencies"
    ARBITRATION = "arbitration"


class RepresentationAvailability(str, Enum):
    AVAILABLE = "available"
    UNKNOWN = "unknown"
    UNAVAILABLE = "unavailable"
    STALE = "stale"


def _identifier(value: object, field_name: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise AffectiveRepresentationError(f"{field_name} must be a safe identifier")
    return value


def _utc(value: object, field_name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise AffectiveRepresentationError(f"{field_name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _finite(value: object, field_name: str, *, minimum: float, maximum: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AffectiveRepresentationError(f"{field_name} must be numeric")
    numeric = float(value)
    if not math.isfinite(numeric) or not minimum <= numeric <= maximum:
        raise AffectiveRepresentationError(f"{field_name} must be finite and within bounds")
    return numeric


def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({str(k): _freeze(v) for k, v in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(_freeze(v) for v in value)
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return float(value)
    raise AffectiveRepresentationError("summary values must be finite JSON-compatible data")


def _plain(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_plain(v) for v in value]
    return value


@dataclass(frozen=True, slots=True)
class AffectiveStateRefs:
    """Explicit references supplied by the owning modules; None means unavailable."""

    appraisal_results: tuple[AppraisalRunResult, ...] | None = None
    episodes: tuple[EmotionEpisode, ...] | None = None
    emotion_graph: EmotionGraph | None = None
    core_affect: CoreAffectState | None = None
    mood: MoodState | None = None
    sentiment_dispositions: tuple[SentimentDisposition, ...] | None = None
    motivational_tendencies: tuple[MotivationalTendency, ...] | None = None
    arbitration_results: tuple[ArbitrationResult, ...] | None = None

    def __post_init__(self) -> None:
        for name in (
            "appraisal_results", "episodes", "sentiment_dispositions",
            "motivational_tendencies", "arbitration_results",
        ):
            value = getattr(self, name)
            if value is not None:
                if not isinstance(value, (tuple, list)):
                    raise RepresentationInputError(f"{name} must be a tuple/list or None")
                object.__setattr__(self, name, tuple(value))
        typed = (
            ("appraisal_results", AppraisalRunResult),
            ("episodes", EmotionEpisode),
            ("sentiment_dispositions", SentimentDisposition),
            ("motivational_tendencies", MotivationalTendency),
            ("arbitration_results", ArbitrationResult),
        )
        for name, expected in typed:
            value = getattr(self, name)
            if value is not None and any(not isinstance(item, expected) for item in value):
                raise RepresentationInputError(f"{name} contains an invalid source type")
        for name, expected in (
            ("emotion_graph", EmotionGraph),
            ("core_affect", CoreAffectState),
            ("mood", MoodState),
        ):
            value = getattr(self, name)
            if value is not None and not isinstance(value, expected):
                raise RepresentationInputError(f"{name} contains an invalid source type")


@dataclass(frozen=True, slots=True)
class AffectiveRepresentationConfig:
    config_id: str = "efes.affective_representation.default"
    version: str = "1"
    max_source_age_seconds: float = 86_400.0
    max_sources: int = MAX_REPRESENTATION_SOURCES
    schema_version: int = AFFECTIVE_REPRESENTATION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "config_id", _identifier(self.config_id, "config_id"))
        object.__setattr__(self, "version", _identifier(self.version, "version"))
        object.__setattr__(
            self, "max_source_age_seconds",
            _finite(self.max_source_age_seconds, "max_source_age_seconds", minimum=1.0, maximum=31_536_000.0),
        )
        if isinstance(self.max_sources, bool) or not isinstance(self.max_sources, int) or not 1 <= self.max_sources <= MAX_REPRESENTATION_SOURCES:
            raise RepresentationCapacityError("max_sources is outside supported bounds")
        if self.schema_version != AFFECTIVE_REPRESENTATION_SCHEMA_VERSION:
            raise RepresentationCompatibilityError("unsupported representation config schema")


@dataclass(frozen=True, slots=True)
class RepresentationComponent:
    """Minimal summary of one source collection, with opaque source references."""

    kind: RepresentationComponentKind
    availability: RepresentationAvailability
    source_refs: tuple[str, ...]
    observed_at: datetime | None
    revision: int | None
    schema_versions: tuple[int, ...]
    algorithm_versions: tuple[str, ...]
    evidence_status: EvidenceStatus
    provenance: tuple[str, ...]
    summary: Mapping[str, Any]
    diagnostic_codes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.kind, RepresentationComponentKind):
            raise AffectiveRepresentationError("component kind is invalid")
        if not isinstance(self.availability, RepresentationAvailability):
            raise AffectiveRepresentationError("component availability is invalid")
        if not isinstance(self.evidence_status, EvidenceStatus):
            raise AffectiveRepresentationError("component evidence_status is invalid")
        refs = tuple(_identifier(x, "source_ref") for x in self.source_refs)
        if len(refs) != len(set(refs)) or len(refs) > MAX_REPRESENTATION_SOURCES:
            raise RepresentationCapacityError("component source references are duplicated or oversized")
        object.__setattr__(self, "source_refs", refs)
        if self.observed_at is not None:
            object.__setattr__(self, "observed_at", _utc(self.observed_at, "observed_at"))
        if self.revision is not None and (
            isinstance(self.revision, bool) or not isinstance(self.revision, int) or self.revision < 1
        ):
            raise AffectiveRepresentationError("revision must be a positive integer or None")
        versions = tuple(self.schema_versions)
        if any(isinstance(v, bool) or not isinstance(v, int) or v < 1 for v in versions):
            raise AffectiveRepresentationError("schema_versions must be positive integers")
        object.__setattr__(self, "schema_versions", tuple(sorted(set(versions))))
        algorithms = tuple(_identifier(x, "algorithm_version") for x in self.algorithm_versions)
        object.__setattr__(self, "algorithm_versions", tuple(sorted(set(algorithms))))
        provenance = tuple(_identifier(x, "provenance") for x in self.provenance)
        object.__setattr__(self, "provenance", tuple(sorted(set(provenance))))
        diagnostics = tuple(_identifier(x, "diagnostic_code") for x in self.diagnostic_codes)
        object.__setattr__(self, "diagnostic_codes", diagnostics)
        if not isinstance(self.summary, Mapping):
            raise AffectiveRepresentationError("summary must be a mapping")
        frozen = _freeze(self.summary)
        encoded = json.dumps(_plain(frozen), sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
        if len(encoded) > MAX_REPRESENTATION_SUMMARY_BYTES:
            raise RepresentationCapacityError("component summary exceeds size limit")
        object.__setattr__(self, "summary", frozen)
        if self.availability is RepresentationAvailability.UNAVAILABLE and (refs or self.observed_at is not None):
            raise AffectiveRepresentationError("unavailable components cannot claim source references")

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "availability": self.availability.value,
            "source_refs": list(self.source_refs),
            "observed_at": self.observed_at.isoformat() if self.observed_at else None,
            "revision": self.revision,
            "schema_versions": list(self.schema_versions),
            "algorithm_versions": list(self.algorithm_versions),
            "evidence_status": self.evidence_status.value,
            "provenance": list(self.provenance),
            "summary": _plain(self.summary),
            "diagnostic_codes": list(self.diagnostic_codes),
        }

    @classmethod
    def from_dict(cls, payload: object) -> "RepresentationComponent":
        expected = {
            "kind", "availability", "source_refs", "observed_at", "revision",
            "schema_versions", "algorithm_versions", "evidence_status",
            "provenance", "summary", "diagnostic_codes",
        }
        if not isinstance(payload, Mapping) or set(payload) != expected:
            raise AffectiveRepresentationError("RepresentationComponent fields are invalid")
        try:
            return cls(
                kind=RepresentationComponentKind(payload["kind"]),
                availability=RepresentationAvailability(payload["availability"]),
                source_refs=tuple(payload["source_refs"]),
                observed_at=datetime.fromisoformat(payload["observed_at"]) if payload["observed_at"] else None,
                revision=payload["revision"],
                schema_versions=tuple(payload["schema_versions"]),
                algorithm_versions=tuple(payload["algorithm_versions"]),
                evidence_status=EvidenceStatus(payload["evidence_status"]),
                provenance=tuple(payload["provenance"]),
                summary=payload["summary"],
                diagnostic_codes=tuple(payload["diagnostic_codes"]),
            )
        except (TypeError, ValueError, KeyError) as exc:
            if isinstance(exc, AffectiveRepresentationError):
                raise
            raise AffectiveRepresentationError("invalid serialized component") from exc


@dataclass(frozen=True, slots=True)
class AffectiveRepresentation:
    representation_id: str
    generated_at: datetime
    config_id: str
    config_version: str
    components: tuple[RepresentationComponent, ...]
    schema_version: int = AFFECTIVE_REPRESENTATION_SCHEMA_VERSION
    algorithm_version: str = AFFECTIVE_REPRESENTATION_ALGORITHM_VERSION

    def __post_init__(self) -> None:
        object.__setattr__(self, "representation_id", _identifier(self.representation_id, "representation_id"))
        object.__setattr__(self, "generated_at", _utc(self.generated_at, "generated_at"))
        object.__setattr__(self, "config_id", _identifier(self.config_id, "config_id"))
        object.__setattr__(self, "config_version", _identifier(self.config_version, "config_version"))
        object.__setattr__(self, "algorithm_version", _identifier(self.algorithm_version, "algorithm_version"))
        components = tuple(self.components)
        if len(components) != len(RepresentationComponentKind) or any(not isinstance(x, RepresentationComponent) for x in components):
            raise AffectiveRepresentationError("representation must contain exactly one entry per component kind")
        if {x.kind for x in components} != set(RepresentationComponentKind):
            raise AffectiveRepresentationError("representation component kinds are incomplete or duplicated")
        if any(x.observed_at is not None and x.observed_at > self.generated_at for x in components):
            raise RepresentationInputError("representation cannot reference future-dated sources")
        if self.schema_version != AFFECTIVE_REPRESENTATION_SCHEMA_VERSION:
            raise RepresentationCompatibilityError("unsupported representation schema")
        components = tuple(sorted(components, key=lambda x: x.kind.value))
        object.__setattr__(self, "components", components)
        body = {
            "generated_at": self.generated_at.isoformat(),
            "config_id": self.config_id,
            "config_version": self.config_version,
            "components": [x.to_dict() for x in components],
            "schema_version": self.schema_version,
            "algorithm_version": self.algorithm_version,
        }
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
        expected_id = f"affective-representation:{sha256(canonical).hexdigest()[:32]}"
        if self.representation_id != expected_id:
            raise AffectiveRepresentationError("representation_id does not match snapshot content")

    @property
    def stale(self) -> bool:
        return any(x.availability is RepresentationAvailability.STALE for x in self.components)

    @property
    def complete(self) -> bool:
        return all(x.availability is RepresentationAvailability.AVAILABLE for x in self.components)

    def to_dict(self) -> dict[str, Any]:
        return {
            "representation_id": self.representation_id,
            "generated_at": self.generated_at.isoformat(),
            "config_id": self.config_id,
            "config_version": self.config_version,
            "components": [x.to_dict() for x in self.components],
            "schema_version": self.schema_version,
            "algorithm_version": self.algorithm_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "AffectiveRepresentation":
        expected = {
            "representation_id", "generated_at", "config_id", "config_version",
            "components", "schema_version", "algorithm_version",
        }
        if not isinstance(payload, Mapping) or set(payload) != expected:
            raise AffectiveRepresentationError("AffectiveRepresentation fields are invalid")
        try:
            if not isinstance(payload["components"], (tuple, list)):
                raise AffectiveRepresentationError("components must be an array")
            return cls(
                representation_id=payload["representation_id"],
                generated_at=datetime.fromisoformat(payload["generated_at"]),
                config_id=payload["config_id"],
                config_version=payload["config_version"],
                components=tuple(RepresentationComponent.from_dict(x) for x in payload["components"]),
                schema_version=payload["schema_version"],
                algorithm_version=payload["algorithm_version"],
            )
        except (TypeError, ValueError, KeyError) as exc:
            if isinstance(exc, AffectiveRepresentationError):
                raise
            raise AffectiveRepresentationError("invalid serialized representation") from exc


class AffectiveRepresentationBuilder:
    """Pure builder: reads validated source snapshots and never mutates them."""

    def __init__(self, config: AffectiveRepresentationConfig | None = None) -> None:
        self.config = config or AffectiveRepresentationConfig()
        if not isinstance(self.config, AffectiveRepresentationConfig):
            raise TypeError("config must be AffectiveRepresentationConfig")

    def build(self, state_refs: AffectiveStateRefs, *, generated_at: datetime) -> AffectiveRepresentation:
        if not isinstance(state_refs, AffectiveStateRefs):
            raise TypeError("state_refs must be AffectiveStateRefs")
        now = _utc(generated_at, "generated_at")
        components = (
            self._appraisal(state_refs.appraisal_results, now),
            self._episodes(state_refs.episodes, now),
            self._graph(state_refs.emotion_graph, now),
            self._core_affect(state_refs.core_affect, now),
            self._mood(state_refs.mood, now),
            self._dispositions(state_refs.sentiment_dispositions, now),
            self._tendencies(state_refs.motivational_tendencies, now),
            self._arbitration(state_refs.arbitration_results, now),
        )
        if sum(len(x.source_refs) for x in components) > self.config.max_sources:
            raise RepresentationCapacityError("representation source count exceeds configured maximum")
        components = tuple(sorted(components, key=lambda x: x.kind.value))
        body = {
            "generated_at": now.isoformat(),
            "config_id": self.config.config_id,
            "config_version": self.config.version,
            "components": [x.to_dict() for x in components],
            "schema_version": AFFECTIVE_REPRESENTATION_SCHEMA_VERSION,
            "algorithm_version": AFFECTIVE_REPRESENTATION_ALGORITHM_VERSION,
        }
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
        identifier = f"affective-representation:{sha256(canonical).hexdigest()[:32]}"
        return AffectiveRepresentation(
            representation_id=identifier,
            generated_at=now,
            config_id=self.config.config_id,
            config_version=self.config.version,
            components=components,
        )

    def _component(
        self, kind: RepresentationComponentKind, items: tuple[Any, ...] | None,
        *, refs: tuple[str, ...], observed: datetime | None, revision: int | None,
        schema: tuple[int, ...], algorithms: tuple[str, ...], evidence: EvidenceStatus,
        provenance: tuple[str, ...], summary: Mapping[str, Any], now: datetime,
        diagnostics: tuple[str, ...] = (),
    ) -> RepresentationComponent:
        if items is None:
            return RepresentationComponent(
                kind, RepresentationAvailability.UNAVAILABLE, (), None, None, (), (),
                EvidenceStatus.UNKNOWN, (), {"available": False}, ("source_unavailable",),
            )
        if observed is not None and observed > now:
            raise RepresentationInputError(f"{kind.value} source timestamp is in the future")
        if any(v != 1 for v in schema):
            raise RepresentationCompatibilityError(f"{kind.value} source schema version is unsupported")
        stale = observed is not None and now - observed > timedelta(seconds=self.config.max_source_age_seconds)
        availability = (
            RepresentationAvailability.STALE if stale
            else RepresentationAvailability.AVAILABLE
        )
        codes = tuple(diagnostics) + (("source_stale",) if stale else ())
        return RepresentationComponent(
            kind, availability, refs, observed, revision, schema, algorithms,
            evidence, provenance, summary, codes,
        )

    def _appraisal(self, items, now):
        if items is None:
            return self._component(RepresentationComponentKind.APPRAISAL, None, refs=(), observed=None, revision=None, schema=(), algorithms=(), evidence=EvidenceStatus.UNKNOWN, provenance=(), summary={}, now=now)
        profiles = tuple(sorted((x.profile for x in items), key=lambda x: x.profile_id))
        refs = tuple(sorted(x.profile_id for x in profiles))
        times = [x.created_at for x in profiles]
        observed = max(times) if times else None
        provenance = tuple(sorted({p for x in profiles for d in x.dimensions.values() for p in d.provenance}))
        evidence = _least_evidence([d.status for x in profiles for d in x.dimensions.values()])
        return self._component(RepresentationComponentKind.APPRAISAL, items, refs=refs, observed=observed, revision=None, schema=tuple(x.schema_version for x in profiles), algorithms=tuple(x.algorithm_version for x in profiles), evidence=evidence, provenance=provenance, summary={"profile_count": len(profiles), "event_refs": sorted({x.event_id for x in profiles}), "dimension_count": sum(len(x.dimensions) for x in profiles)}, now=now)

    def _episodes(self, items, now):
        if items is None:
            return self._component(RepresentationComponentKind.EPISODES, None, refs=(), observed=None, revision=None, schema=(), algorithms=(), evidence=EvidenceStatus.UNKNOWN, provenance=(), summary={}, now=now)
        active = tuple(sorted(
            (x for x in items if x.state is EpisodeState.ACTIVE),
            key=lambda x: x.episode_id,
        ))
        refs = tuple(sorted(x.episode_id for x in active))
        observed = max((x.updated_at for x in active), default=None)
        statuses = [c.status for x in active for c in x.components]
        provenance = tuple(sorted({p for x in active for c in x.components for p in c.provenance}))
        evidence = _least_evidence(statuses)
        schemas = tuple(x.schema_version for x in active)
        algorithms = tuple(x.appraisal_schema_id for x in active)
        return self._component(RepresentationComponentKind.EPISODES, items, refs=refs, observed=observed, revision=None, schema=schemas, algorithms=algorithms, evidence=evidence, provenance=provenance, summary={"active_count": len(active), "episode_refs": list(refs), "event_refs": sorted({x.event_id for x in active})}, now=now)

    def _graph(self, item, now):
        if item is None:
            return self._component(RepresentationComponentKind.EMOTION_GRAPH, None, refs=(), observed=None, revision=None, schema=(), algorithms=(), evidence=EvidenceStatus.UNKNOWN, provenance=(), summary={}, now=now)
        provenance = tuple(sorted({p for edge in item.edges for p in edge.provenance}))
        evidence = _least_evidence([edge.status for edge in item.edges])
        return self._component(RepresentationComponentKind.EMOTION_GRAPH, (item,), refs=(item.graph_id,), observed=item.updated_at, revision=item.revision, schema=(item.schema_version,), algorithms=(), evidence=evidence, provenance=provenance, summary={"episode_count": len(item.episodes), "edge_count": len(item.edges), "edge_refs": sorted(x.edge_id for x in item.edges)}, now=now)

    def _core_affect(self, item, now):
        if item is None:
            return self._component(RepresentationComponentKind.CORE_AFFECT, None, refs=(), observed=None, revision=None, schema=(), algorithms=(), evidence=EvidenceStatus.UNKNOWN, provenance=(), summary={}, now=now)
        axes = (item.valence, item.arousal)
        evidence = _least_evidence([x.status for x in axes])
        provenance = tuple(sorted({p for x in axes for p in x.provenance}))
        summary = {"state_ref": item.state_id, "source_event_ref": item.source_event_id, "valence": {"value": item.valence.value, "status": item.valence.status.value}, "arousal": {"value": item.arousal.value, "status": item.arousal.status.value}}
        return self._component(RepresentationComponentKind.CORE_AFFECT, (item,), refs=(item.state_id,), observed=item.observed_at, revision=None, schema=(item.schema_version,), algorithms=(item.algorithm_version,), evidence=evidence, provenance=provenance, summary=summary, now=now)

    def _mood(self, item, now):
        if item is None:
            return self._component(RepresentationComponentKind.MOOD, None, refs=(), observed=None, revision=None, schema=(), algorithms=(), evidence=EvidenceStatus.UNKNOWN, provenance=(), summary={}, now=now)
        return self._component(RepresentationComponentKind.MOOD, (item,), refs=(item.mood_id,), observed=item.updated_at, revision=item.revision, schema=(item.schema_version,), algorithms=(item.algorithm_version,), evidence=EvidenceStatus.DERIVED, provenance=item.source_event_ids, summary={"config_ref": item.config_id, "config_version": item.config_version, "valence": item.valence, "arousal": item.arousal, "baseline_valence": item.baseline_valence, "baseline_arousal": item.baseline_arousal}, now=now)

    def _dispositions(self, items, now):
        if items is None:
            return self._component(RepresentationComponentKind.SENTIMENT_DISPOSITIONS, None, refs=(), observed=None, revision=None, schema=(), algorithms=(), evidence=EvidenceStatus.UNKNOWN, provenance=(), summary={}, now=now)
        active = tuple(sorted(
            (x for x in items if x.status is SentimentDispositionStatus.ACTIVE and x.valid_until > now),
            key=lambda x: (x.disposition_id, x.revision),
        ))
        refs = tuple(sorted(f"{x.disposition_id}.r{x.revision}" for x in active))
        observed = max((x.updated_at for x in active), default=None)
        evidence = _least_evidence([x.evidence_status for x in active])
        provenance = tuple(sorted({p for x in active for p in x.provenance}))
        return self._component(RepresentationComponentKind.SENTIMENT_DISPOSITIONS, items, refs=refs, observed=observed, revision=max((x.revision for x in active), default=None), schema=tuple(x.schema_version for x in active), algorithms=tuple(x.algorithm_version for x in active), evidence=evidence, provenance=provenance, summary={"active_count": len(active), "dispositions": [{"ref": f"{x.disposition_id}.r{x.revision}", "target_ref": x.target_ref, "stance": x.stance.value, "valence": x.valence, "importance": x.importance} for x in active]}, now=now)

    def _tendencies(self, items, now):
        if items is None:
            return self._component(RepresentationComponentKind.MOTIVATIONAL_TENDENCIES, None, refs=(), observed=None, revision=None, schema=(), algorithms=(), evidence=EvidenceStatus.UNKNOWN, provenance=(), summary={}, now=now)
        current = tuple(sorted(
            (x for x in items if x.expires_at > now),
            key=lambda x: x.tendency_id,
        ))
        refs = tuple(sorted(x.tendency_id for x in current))
        observed = max((x.created_at for x in current), default=None)
        evidence = _least_evidence([x.evidence_status for x in current])
        provenance = tuple(sorted({p for x in current for p in x.provenance}))
        return self._component(RepresentationComponentKind.MOTIVATIONAL_TENDENCIES, items, refs=refs, observed=observed, revision=None, schema=tuple(x.schema_version for x in current), algorithms=tuple(x.algorithm_version for x in current), evidence=evidence, provenance=provenance, summary={"active_count": len(current), "tendencies": [{"ref": x.tendency_id, "kind": x.kind.value, "priority": x.priority, "urgency": x.urgency, "status": x.evidence_status.value} for x in current]}, now=now)

    def _arbitration(self, items, now):
        if items is None:
            return self._component(RepresentationComponentKind.ARBITRATION, None, refs=(), observed=None, revision=None, schema=(), algorithms=(), evidence=EvidenceStatus.UNKNOWN, provenance=(), summary={}, now=now)
        items = tuple(sorted(items, key=lambda x: (x.policy_id, x.policy_version, x.event_id)))
        refs = tuple(f"{x.policy_id}:{x.policy_version}:{x.event_id}" for x in items)
        observed = max((x.evaluated_at for x in items), default=None)
        selected = tuple(sorted(
            (t for x in items for t in x.selected),
            key=lambda x: x.tendency_id,
        ))
        evidence = _least_evidence([x.evidence_status for x in selected])
        provenance = tuple(sorted({p for x in selected for p in x.provenance}))
        return self._component(RepresentationComponentKind.ARBITRATION, items, refs=refs, observed=observed, revision=None, schema=(), algorithms=tuple(x.algorithm_version for x in items), evidence=evidence, provenance=provenance, summary={"result_count": len(items), "selected_tendency_refs": sorted(x.tendency_id for x in selected), "suppressed_count": sum(len(x.suppressed) for x in items)}, now=now)


def _least_evidence(statuses: list[EvidenceStatus]) -> EvidenceStatus:
    if not statuses:
        return EvidenceStatus.UNKNOWN
    if EvidenceStatus.UNKNOWN in statuses:
        return EvidenceStatus.UNKNOWN
    if EvidenceStatus.INFERRED in statuses:
        return EvidenceStatus.INFERRED
    if EvidenceStatus.DERIVED in statuses:
        return EvidenceStatus.DERIVED
    return EvidenceStatus.OBSERVED
