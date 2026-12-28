"""Immutable episode graph snapshots for coexistence and typed relations."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping
from uuid import uuid4

from .contracts import EFESContractError, EvidenceStatus
from .episodes import EmotionEpisode, EpisodeComponentKind, EpisodeState


MAX_GRAPH_EPISODES = 128
MAX_ACTIVE_EPISODES = 64
MAX_GRAPH_EDGES = 512
_SAFE_ID_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._:-")


class EmotionGraphError(ValueError):
    """Raised when an emotion graph snapshot or its relationships are invalid."""


class GraphRelation(str, Enum):
    CO_OCCURS_WITH = "co_occurs_with"
    SHARES_CONTEXT = "shares_context"
    COMPONENT_OVERLAP = "component_overlap"
    COMPONENT_CONFLICT = "component_conflict"
    SUPERSEDES = "supersedes"
    CONTRASTS_WITH = "contrasts_with"
    RELATED_TO = "related_to"


_SYMMETRIC_RELATIONS = {
    GraphRelation.CO_OCCURS_WITH,
    GraphRelation.SHARES_CONTEXT,
    GraphRelation.COMPONENT_OVERLAP,
    GraphRelation.COMPONENT_CONFLICT,
    GraphRelation.CONTRASTS_WITH,
    GraphRelation.RELATED_TO,
}


def _safe_id(value: object, field_name: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 128
        or value[0] not in _SAFE_ID_CHARS
        or any(char not in _SAFE_ID_CHARS for char in value)
    ):
        raise EmotionGraphError(f"{field_name} must be a safe identifier")
    return value


def _utc(value: object, field_name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise EmotionGraphError(f"{field_name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _refs(value: object, field_name: str) -> tuple[str, ...]:
    if not isinstance(value, (tuple, list)):
        raise EmotionGraphError(f"{field_name} must be a sequence")
    refs = tuple(_safe_id(item, field_name) for item in value)
    if len(refs) != len(set(refs)):
        raise EmotionGraphError(f"{field_name} must not contain duplicates")
    return refs


def _exact(payload: object, fields: set[str], name: str) -> Mapping[str, Any]:
    if not isinstance(payload, Mapping) or any(not isinstance(k, str) for k in payload):
        raise EmotionGraphError(f"{name} must be an object with string keys")
    if set(payload) != fields:
        raise EmotionGraphError(f"{name} has missing or unexpected fields")
    return payload


@dataclass(frozen=True, slots=True)
class GraphEndpoint:
    """Reference to an episode or to one named component inside an episode."""

    episode_id: str
    component_id: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "episode_id", _safe_id(self.episode_id, "episode_id"))
        if self.component_id is not None:
            object.__setattr__(
                self, "component_id", _safe_id(self.component_id, "component_id")
            )

    def sort_key(self) -> tuple[str, str]:
        return (self.episode_id, self.component_id or "")

    def to_dict(self) -> dict[str, Any]:
        return {"episode_id": self.episode_id, "component_id": self.component_id}

    @classmethod
    def from_dict(cls, payload: object) -> "GraphEndpoint":
        data = _exact(payload, {"episode_id", "component_id"}, "GraphEndpoint")
        return cls(data["episode_id"], data["component_id"])


@dataclass(frozen=True, slots=True)
class EmotionGraphEdge:
    """Typed relationship between two episode/component endpoints.

    Relations are structural descriptions. None of the relation names,
    including SUPERSEDES, grants execution authority or proves a causal theory.
    """

    edge_id: str
    source: GraphEndpoint
    target: GraphEndpoint
    relation: GraphRelation
    status: EvidenceStatus
    confidence: float | None
    provenance: tuple[str, ...]
    created_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "edge_id", _safe_id(self.edge_id, "edge_id"))
        if not isinstance(self.source, GraphEndpoint) or not isinstance(self.target, GraphEndpoint):
            raise EmotionGraphError("edge endpoints must be GraphEndpoint objects")
        if self.source == self.target:
            raise EmotionGraphError("self-referential graph edges are not allowed")
        if not isinstance(self.relation, GraphRelation):
            raise EmotionGraphError("relation must be a GraphRelation")
        if not isinstance(self.status, EvidenceStatus):
            raise EmotionGraphError("status must be EvidenceStatus")
        if self.confidence is not None:
            if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)):
                raise EmotionGraphError("confidence must be a finite value in [0, 1]")
            try:
                confidence = float(self.confidence)
            except (OverflowError, ValueError) as exc:
                raise EmotionGraphError("confidence must be a finite value in [0, 1]") from exc
            if not 0.0 <= confidence <= 1.0 or confidence != confidence or confidence in (float("inf"), float("-inf")):
                raise EmotionGraphError("confidence must be a finite value in [0, 1]")
            object.__setattr__(self, "confidence", confidence)
        if self.status is EvidenceStatus.UNKNOWN and self.confidence is not None:
            raise EmotionGraphError("UNKNOWN edges cannot carry confidence")
        provenance = _refs(self.provenance, "provenance")
        if self.status is not EvidenceStatus.UNKNOWN and not provenance:
            raise EmotionGraphError("known graph relations require provenance")
        object.__setattr__(self, "provenance", provenance)
        object.__setattr__(self, "created_at", _utc(self.created_at, "created_at"))

        component_relation = self.relation in (
            GraphRelation.COMPONENT_OVERLAP,
            GraphRelation.COMPONENT_CONFLICT,
        )
        if component_relation and (
            self.source.component_id is None or self.target.component_id is None
        ):
            raise EmotionGraphError("component relations require component-level endpoints")
        if self.relation in (GraphRelation.SUPERSEDES, GraphRelation.CO_OCCURS_WITH) and (
            self.source.component_id is not None or self.target.component_id is not None
        ):
            raise EmotionGraphError("SUPERSEDES and CO_OCCURS_WITH must connect whole episodes")

    def duplicate_key(self) -> tuple[Any, ...]:
        left, right = self.source, self.target
        if self.relation in _SYMMETRIC_RELATIONS and right.sort_key() < left.sort_key():
            left, right = right, left
        return (left, right, self.relation)

    def to_dict(self) -> dict[str, Any]:
        return {
            "edge_id": self.edge_id,
            "source": self.source.to_dict(),
            "target": self.target.to_dict(),
            "relation": self.relation.value,
            "status": self.status.value,
            "confidence": self.confidence,
            "provenance": list(self.provenance),
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, payload: object) -> "EmotionGraphEdge":
        data = _exact(
            payload,
            {
                "edge_id", "source", "target", "relation", "status",
                "confidence", "provenance", "created_at",
            },
            "EmotionGraphEdge",
        )
        try:
            return cls(
                edge_id=data["edge_id"],
                source=GraphEndpoint.from_dict(data["source"]),
                target=GraphEndpoint.from_dict(data["target"]),
                relation=GraphRelation(data["relation"]),
                status=EvidenceStatus(data["status"]),
                confidence=data["confidence"],
                provenance=_refs(data["provenance"], "provenance"),
                created_at=datetime.fromisoformat(data["created_at"]),
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, EmotionGraphError):
                raise
            raise EmotionGraphError("invalid serialized graph edge") from exc


@dataclass(frozen=True, slots=True)
class EmotionGraph:
    """Immutable bounded graph that can contain multiple active episodes."""

    graph_id: str
    episodes: tuple[EmotionEpisode, ...]
    edges: tuple[EmotionGraphEdge, ...]
    revision: int
    created_at: datetime
    updated_at: datetime
    schema_version: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "graph_id", _safe_id(self.graph_id, "graph_id"))
        for name in ("revision", "schema_version"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise EmotionGraphError(f"{name} must be a positive integer")
        created_at = _utc(self.created_at, "created_at")
        updated_at = _utc(self.updated_at, "updated_at")
        if updated_at < created_at:
            raise EmotionGraphError("updated_at cannot be earlier than created_at")
        object.__setattr__(self, "created_at", created_at)
        object.__setattr__(self, "updated_at", updated_at)

        episodes = tuple(self.episodes)
        edges = tuple(self.edges)
        if len(episodes) > MAX_GRAPH_EPISODES:
            raise EmotionGraphError(f"graph cannot contain more than {MAX_GRAPH_EPISODES} episodes")
        if len(edges) > MAX_GRAPH_EDGES:
            raise EmotionGraphError(f"graph cannot contain more than {MAX_GRAPH_EDGES} edges")
        if any(not isinstance(item, EmotionEpisode) for item in episodes):
            raise EmotionGraphError("episodes must contain EmotionEpisode objects")
        if any(not isinstance(item, EmotionGraphEdge) for item in edges):
            raise EmotionGraphError("edges must contain EmotionGraphEdge objects")

        episode_map = {item.episode_id: item for item in episodes}
        if len(episode_map) != len(episodes):
            raise EmotionGraphError("episode IDs must be unique in a graph")
        active_count = sum(item.state is EpisodeState.ACTIVE for item in episodes)
        if active_count > MAX_ACTIVE_EPISODES:
            raise EmotionGraphError(f"graph cannot contain more than {MAX_ACTIVE_EPISODES} active episodes")

        edge_ids = [item.edge_id for item in edges]
        if len(edge_ids) != len(set(edge_ids)):
            raise EmotionGraphError("edge IDs must be unique")
        relation_keys: set[tuple[Any, ...]] = set()
        for edge in edges:
            if edge.source.episode_id not in episode_map or edge.target.episode_id not in episode_map:
                raise EmotionGraphError("edge references an episode outside this graph")
            source_episode = episode_map[edge.source.episode_id]
            target_episode = episode_map[edge.target.episode_id]
            if edge.source.component_id is not None and edge.source.component_id not in {
                item.component_id for item in source_episode.components
            }:
                raise EmotionGraphError("edge source component does not exist")
            if edge.target.component_id is not None and edge.target.component_id not in {
                item.component_id for item in target_episode.components
            }:
                raise EmotionGraphError("edge target component does not exist")
            if edge.relation is GraphRelation.SUPERSEDES:
                if source_episode.state is not EpisodeState.ACTIVE:
                    raise EmotionGraphError("SUPERSEDES source episode must be ACTIVE")
                if target_episode.state is not EpisodeState.SUPERSEDED:
                    raise EmotionGraphError("SUPERSEDES target episode must be SUPERSEDED")
            if edge.relation is GraphRelation.SHARES_CONTEXT:
                if edge.source.component_id is None or edge.target.component_id is None:
                    raise EmotionGraphError("SHARES_CONTEXT requires component-level endpoints")
                source_component = next(
                    item for item in source_episode.components
                    if item.component_id == edge.source.component_id
                )
                target_component = next(
                    item for item in target_episode.components
                    if item.component_id == edge.target.component_id
                )
                if (
                    source_component.kind is not EpisodeComponentKind.CONTEXT
                    or target_component.kind is not EpisodeComponentKind.CONTEXT
                    or source_component.name != target_component.name
                    or source_component.value != target_component.value
                ):
                    raise EmotionGraphError(
                        "SHARES_CONTEXT requires equivalent CONTEXT components"
                    )
            if edge.relation in (GraphRelation.COMPONENT_OVERLAP, GraphRelation.COMPONENT_CONFLICT):
                source_component = next(
                    item for item in source_episode.components
                    if item.component_id == edge.source.component_id
                )
                target_component = next(
                    item for item in target_episode.components
                    if item.component_id == edge.target.component_id
                )
                if source_component.name != target_component.name:
                    raise EmotionGraphError("component relations require matching component names")
                source_value = source_component.value.get("value")
                target_value = target_component.value.get("value")
                source_status = source_component.status
                target_status = target_component.status
                if edge.relation is GraphRelation.COMPONENT_OVERLAP and (
                    source_value != target_value or source_status is not target_status
                ):
                    raise EmotionGraphError("COMPONENT_OVERLAP requires matching values and evidence status")
                if edge.relation is GraphRelation.COMPONENT_CONFLICT and source_value == target_value:
                    raise EmotionGraphError("COMPONENT_CONFLICT requires different component values")
            key = edge.duplicate_key()
            if key in relation_keys:
                raise EmotionGraphError("duplicate graph relation")
            relation_keys.add(key)
            if edge.created_at > updated_at:
                raise EmotionGraphError("edge cannot be newer than graph updated_at")
        for episode in episodes:
            if episode.created_at < created_at or episode.created_at > updated_at:
                raise EmotionGraphError("episode timestamp must be within graph lifetime")
        for edge in edges:
            if edge.created_at < created_at:
                raise EmotionGraphError("edge cannot predate graph creation")
        object.__setattr__(self, "episodes", episodes)
        object.__setattr__(self, "edges", edges)

    @classmethod
    def create(cls, *, created_at: datetime | None = None, graph_id: str | None = None) -> "EmotionGraph":
        timestamp = _utc(created_at or datetime.now(timezone.utc), "created_at")
        return cls(
            graph_id=graph_id or f"graph:{uuid4()}",
            episodes=(),
            edges=(),
            revision=1,
            created_at=timestamp,
            updated_at=timestamp,
        )

    def add_episode(
        self, episode: EmotionEpisode, *, added_at: datetime | None = None
    ) -> "EmotionGraph":
        if not isinstance(episode, EmotionEpisode):
            raise TypeError("episode must be an EmotionEpisode")
        timestamp = _utc(added_at or datetime.now(timezone.utc), "added_at")
        if timestamp < self.updated_at or episode.created_at > timestamp:
            raise EmotionGraphError("episode addition time must be monotonic and not precede episode creation")
        return replace(
            self,
            episodes=(*self.episodes, episode),
            revision=self.revision + 1,
            updated_at=timestamp,
        )

    def add_edge(
        self, edge: EmotionGraphEdge, *, added_at: datetime | None = None
    ) -> "EmotionGraph":
        if not isinstance(edge, EmotionGraphEdge):
            raise TypeError("edge must be an EmotionGraphEdge")
        timestamp = _utc(added_at or datetime.now(timezone.utc), "added_at")
        if timestamp < self.updated_at or edge.created_at > timestamp:
            raise EmotionGraphError("edge addition time must be monotonic and not precede edge creation")
        return replace(
            self,
            edges=(*self.edges, edge),
            revision=self.revision + 1,
            updated_at=timestamp,
        )

    def get_episode(self, episode_id: str) -> EmotionEpisode:
        for episode in self.episodes:
            if episode.episode_id == episode_id:
                return episode
        raise KeyError(episode_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "graph_id": self.graph_id,
            "episodes": [item.to_dict() for item in self.episodes],
            "edges": [item.to_dict() for item in self.edges],
            "revision": self.revision,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "schema_version": self.schema_version,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "EmotionGraph":
        data = _exact(
            payload,
            {"graph_id", "episodes", "edges", "revision", "created_at", "updated_at", "schema_version"},
            "EmotionGraph",
        )
        if not isinstance(data["episodes"], (tuple, list)) or not isinstance(data["edges"], (tuple, list)):
            raise EmotionGraphError("episodes and edges must be JSON arrays")
        try:
            return cls(
                graph_id=data["graph_id"],
                episodes=tuple(EmotionEpisode.from_dict(item) for item in data["episodes"]),
                edges=tuple(EmotionGraphEdge.from_dict(item) for item in data["edges"]),
                revision=data["revision"],
                created_at=datetime.fromisoformat(data["created_at"]),
                updated_at=datetime.fromisoformat(data["updated_at"]),
                schema_version=data["schema_version"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, EmotionGraphError):
                raise
            raise EmotionGraphError("invalid serialized emotion graph") from exc
