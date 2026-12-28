"""Bounded, in-memory lifecycle manager for EFES emotion episodes.

I3 coordinates existing P2 immutable episode snapshots with I2 ProfileMatch
results. It is deterministic for the same inputs, rejects stale/conflicting
replays, and never persists, schedules, infers or executes external actions.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import threading
from typing import Iterable

from .appraisal import AppraisalRunResult
from .episodes import (
    EmotionEpisode,
    EpisodeComponent,
    EpisodeComponentKind,
    EpisodeError,
    EpisodeState,
    create_emotion_episode,
    transition_episode,
)
from .graph import MAX_ACTIVE_EPISODES, MAX_GRAPH_EPISODES
from .profiles import (
    MAX_PROFILE_CATALOG_SIZE,
    ProfileMatch,
    ProfileMatchStatus,
)


EPISODE_MANAGER_ID = "efes.episode_manager"
EPISODE_MANAGER_ALGORITHM_VERSION = "efes-episode-manager-v1"
MAX_PROCESSED_MATCHES = 1_024
MAX_MANAGER_BATCH_MATCHES = MAX_PROFILE_CATALOG_SIZE


class EpisodeManagerError(RuntimeError):
    """Base error for EpisodeManager operations."""


class EpisodeManagerInputError(EpisodeManagerError, ValueError):
    """Raised when a caller supplies incompatible or invalid inputs."""


class EpisodeManagerCapacityError(EpisodeManagerError):
    """Raised when a configured bounded capacity would be exceeded."""


class EpisodeManagerStaleUpdateError(EpisodeManagerError):
    """Raised when an older appraisal would overwrite a newer revision."""


class EpisodeManagerIdempotencyConflictError(EpisodeManagerError):
    """Raised when the same appraisal identity is replayed with different data."""


@dataclass(frozen=True, slots=True)
class EpisodeUpdateResult:
    """Immutable summary of one atomic EpisodeManager.process operation."""

    created: tuple[EmotionEpisode, ...]
    reused: tuple[EmotionEpisode, ...]
    transitioned: tuple[EmotionEpisode, ...]
    indeterminate_match_ids: tuple[str, ...]
    no_match_ids: tuple[str, ...]
    active_episodes: tuple[EmotionEpisode, ...]

    def __post_init__(self) -> None:
        for name in ("created", "reused", "transitioned", "active_episodes"):
            values = tuple(getattr(self, name))
            if any(not isinstance(item, EmotionEpisode) for item in values):
                raise TypeError(f"{name} must contain EmotionEpisode objects")
            object.__setattr__(self, name, values)
        for name in ("indeterminate_match_ids", "no_match_ids"):
            values = tuple(getattr(self, name))
            if any(not isinstance(item, str) or not item for item in values):
                raise TypeError(f"{name} must contain non-empty strings")
            if len(values) != len(set(values)):
                raise ValueError(f"{name} must not contain duplicates")
            object.__setattr__(self, name, values)


_BaseKey = tuple[str, str, str]
_AppraisalKey = tuple[str, str, str, str]
_Signature = tuple[object, ...]
_ProcessedEntry = tuple[_Signature, str | None]


def _stable_episode_id(key: _AppraisalKey) -> str:
    digest = sha256("\x1f".join(key).encode("utf-8")).hexdigest()[:32]
    return f"episode:{digest}"


def _base_key(match: ProfileMatch) -> _BaseKey:
    return (match.event_id, match.profile_id, match.profile_version)


def _appraisal_key(match: ProfileMatch) -> _AppraisalKey:
    return (
        match.event_id,
        match.profile_id,
        match.profile_version,
        match.appraisal_profile_id,
    )


def _semantic_signature(match: ProfileMatch) -> _Signature:
    """Fields that must remain identical for an idempotent replay.

    Evaluation timestamps and correlation IDs are metadata, not new evidence.
    The profile match ID and all condition/evidence outcomes remain binding.
    """
    return (
        match.match_id,
        match.match_status,
        match.evidence_status,
        match.coverage,
        match.required_dimensions,
        match.optional_dimensions,
        match.unknown_required_dimensions,
        match.condition_results,
        match.evidence_status,
        match.source_refs,
        match.provenance,
        match.algorithm_id,
        match.algorithm_version,
        match.producer,
        match.profile_version,
        match.confidence,
        match.diagnostics,
    )


def _profile_match_component(match: ProfileMatch) -> EpisodeComponent:
    """Create a bounded metadata-only component; do not copy appraisal values."""
    return EpisodeComponent(
        component_id=f"profile-match:{match.match_id}",
        kind=EpisodeComponentKind.CONTEXT,
        name="profile_match",
        source_ref=match.match_id,
        value={
            "profile_id": match.profile_id,
            "profile_version": match.profile_version,
            "match_id": match.match_id,
            "match_status": match.match_status.value,
            "coverage": match.coverage,
            "evidence_status": match.evidence_status.value,
            "algorithm_id": match.algorithm_id,
            "algorithm_version": match.algorithm_version,
        },
        status=match.evidence_status,
        confidence=None,
        provenance=match.source_refs,
    )


def _with_match_component(
    episode: EmotionEpisode,
    match: ProfileMatch,
) -> EmotionEpisode:
    component = _profile_match_component(match)
    try:
        from dataclasses import replace

        return replace(episode, components=(*episode.components, component))
    except EpisodeError as exc:
        raise EpisodeManagerCapacityError(
            "appraisal components plus the ProfileMatch component exceed "
            "the existing P2 episode component limit"
        ) from exc


class EpisodeManager:
    """Thread-safe in-memory manager for bounded, immutable episode snapshots.

    One active episode is maintained per (event_id, profile_id, version).
    Repeated delivery for the same appraisal_profile_id is idempotent.
    A newer MATCH reappraisal supersedes the previous active episode and
    opens a new deterministic revision. A newer NO_MATCH resolves it.
    INDETERMINATE never closes an active episode because missing evidence is
    not proof that a prior pattern ended.
    """

    def __init__(
        self,
        *,
        max_episodes: int = MAX_GRAPH_EPISODES,
        max_active_episodes: int = MAX_ACTIVE_EPISODES,
        max_processed_matches: int = MAX_PROCESSED_MATCHES,
    ) -> None:
        for name, value, maximum in (
            ("max_episodes", max_episodes, MAX_GRAPH_EPISODES),
            ("max_active_episodes", max_active_episodes, MAX_ACTIVE_EPISODES),
            ("max_processed_matches", max_processed_matches, MAX_PROCESSED_MATCHES),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= maximum:
                raise EpisodeManagerInputError(
                    f"{name} must be an integer within [1, {maximum}]"
                )
        if max_active_episodes > max_episodes:
            raise EpisodeManagerInputError(
                "max_active_episodes cannot exceed max_episodes"
            )
        self._max_episodes = max_episodes
        self._max_active_episodes = max_active_episodes
        self._max_processed_matches = max_processed_matches
        self._lock = threading.RLock()
        self._episodes: dict[str, EmotionEpisode] = {}
        self._active: dict[_BaseKey, str] = {}
        self._processed: dict[_AppraisalKey, _ProcessedEntry] = {}
        self._last_evaluated: dict[_BaseKey, datetime] = {}

    @property
    def episodes(self) -> tuple[EmotionEpisode, ...]:
        """All retained episode snapshots, ordered deterministically by time/ID."""
        with self._lock:
            return tuple(
                sorted(
                    self._episodes.values(),
                    key=lambda item: (item.created_at, item.episode_id),
                )
            )

    @property
    def active_episodes(self) -> tuple[EmotionEpisode, ...]:
        """Current ACTIVE snapshots; terminal history remains retained."""
        with self._lock:
            return self._active_snapshot(self._episodes, self._active)

    def get_episode(self, episode_id: str) -> EmotionEpisode | None:
        if not isinstance(episode_id, str) or not episode_id:
            raise EpisodeManagerInputError("episode_id must be a non-empty string")
        with self._lock:
            return self._episodes.get(episode_id)

    def get_active(
        self,
        *,
        event_id: str | None = None,
        profile_id: str | None = None,
        profile_version: str | None = None,
    ) -> tuple[EmotionEpisode, ...]:
        for name, value in (
            ("event_id", event_id),
            ("profile_id", profile_id),
            ("profile_version", profile_version),
        ):
            if value is not None and (not isinstance(value, str) or not value):
                raise EpisodeManagerInputError(f"{name} must be non-empty text")
        with self._lock:
            items = self._active_snapshot(self._episodes, self._active)
            return tuple(
                item for item in items
                if (event_id is None or item.event_id == event_id)
                and self._matches_profile(item, profile_id, profile_version)
            )

    def get_history(
        self,
        *,
        event_id: str,
        profile_id: str,
        profile_version: str,
    ) -> tuple[EmotionEpisode, ...]:
        for name, value in (
            ("event_id", event_id),
            ("profile_id", profile_id),
            ("profile_version", profile_version),
        ):
            if not isinstance(value, str) or not value:
                raise EpisodeManagerInputError(f"{name} must be non-empty text")
        with self._lock:
            return tuple(
                sorted(
                    (
                        item for item in self._episodes.values()
                        if item.event_id == event_id
                        and self._matches_profile(item, profile_id, profile_version)
                    ),
                    key=lambda item: (item.created_at, item.episode_id),
                )
            )

    def process(
        self,
        appraisal_result: AppraisalRunResult,
        matches: Iterable[ProfileMatch],
    ) -> EpisodeUpdateResult:
        """Atomically apply I2 match results to P2 episode snapshots."""
        if not isinstance(appraisal_result, AppraisalRunResult):
            raise TypeError("appraisal_result must be an AppraisalRunResult")
        if not isinstance(matches, (tuple, list)):
            raise EpisodeManagerInputError("matches must be a tuple or list")
        validated = tuple(matches)
        if len(validated) > MAX_MANAGER_BATCH_MATCHES:
            raise EpisodeManagerInputError(
                f"matches cannot exceed {MAX_MANAGER_BATCH_MATCHES} entries"
            )
        if any(not isinstance(item, ProfileMatch) for item in validated):
            raise TypeError("matches must contain ProfileMatch objects")

        profile = appraisal_result.profile
        for match in validated:
            if match.event_id != profile.event_id:
                raise EpisodeManagerInputError(
                    "ProfileMatch event_id does not match AppraisalRunResult"
                )
            if match.appraisal_profile_id != profile.profile_id:
                raise EpisodeManagerInputError(
                    "ProfileMatch appraisal_profile_id does not match AppraisalRunResult"
                )

        keys = tuple(_base_key(item) for item in validated)
        if len(keys) != len(set(keys)):
            raise EpisodeManagerInputError(
                "one process batch cannot contain duplicate profile_id/version matches"
            )

        ordered = tuple(sorted(validated, key=lambda item: (
            item.profile_id, item.profile_version, item.match_id
        )))

        with self._lock:
            # Work on local copies. An exception leaves the manager unchanged.
            episodes = dict(self._episodes)
            active = dict(self._active)
            processed = dict(self._processed)
            last_evaluated = dict(self._last_evaluated)

            created: list[EmotionEpisode] = []
            reused: list[EmotionEpisode] = []
            transitioned: list[EmotionEpisode] = []
            indeterminate_ids: list[str] = []
            no_match_ids: list[str] = []

            for match in ordered:
                base = _base_key(match)
                key = _appraisal_key(match)
                signature = _semantic_signature(match)
                previous = processed.get(key)

                if previous is not None:
                    previous_signature, previous_episode_id = previous
                    if previous_signature != signature:
                        raise EpisodeManagerIdempotencyConflictError(
                            "the same event/profile/version/appraisal identity "
                            "was replayed with different match semantics"
                        )
                    if previous_episode_id is not None:
                        existing = episodes.get(previous_episode_id)
                        if existing is not None:
                            reused.append(existing)
                    continue

                last_time = last_evaluated.get(base)
                if last_time is not None and match.evaluated_at <= last_time:
                    raise EpisodeManagerStaleUpdateError(
                        "an older or non-monotonic appraisal cannot replace "
                        "the latest event/profile/version evaluation"
                    )

                active_id = active.get(base)
                current = episodes.get(active_id) if active_id is not None else None
                created_episode_id: str | None = None

                if match.match_status is ProfileMatchStatus.MATCH:
                    replacing_active = current is not None
                    projected_total = len(episodes) + 1
                    projected_active = len(active) + (0 if replacing_active else 1)
                    if projected_total > self._max_episodes:
                        raise EpisodeManagerCapacityError(
                            "episode history capacity reached; history is not evicted"
                        )
                    if projected_active > self._max_active_episodes:
                        raise EpisodeManagerCapacityError(
                            "active episode capacity reached"
                        )

                    if current is not None:
                        superseded = transition_episode(
                            current,
                            EpisodeState.SUPERSEDED,
                            changed_at=match.evaluated_at,
                            reason_code="reappraisal_superseded",
                        )
                        episodes[superseded.episode_id] = superseded
                        transitioned.append(superseded)
                        del active[base]

                    episode_id = _stable_episode_id(key)
                    if episode_id in episodes:
                        raise EpisodeManagerIdempotencyConflictError(
                            "deterministic episode ID already exists for an unindexed record"
                        )
                    episode = create_emotion_episode(
                        appraisal_result,
                        episode_id=episode_id,
                        created_at=match.evaluated_at,
                    )
                    episode = _with_match_component(episode, match)
                    episodes[episode.episode_id] = episode
                    active[base] = episode.episode_id
                    created.append(episode)
                    created_episode_id = episode.episode_id

                elif match.match_status is ProfileMatchStatus.NO_MATCH:
                    no_match_ids.append(match.match_id)
                    if current is not None:
                        resolved = transition_episode(
                            current,
                            EpisodeState.RESOLVED,
                            changed_at=match.evaluated_at,
                            reason_code="profile_no_longer_matches",
                        )
                        episodes[resolved.episode_id] = resolved
                        transitioned.append(resolved)
                        del active[base]

                elif match.match_status is ProfileMatchStatus.INDETERMINATE:
                    indeterminate_ids.append(match.match_id)
                    # Lack of evidence must not resolve or supersede an episode.

                else:  # pragma: no cover - ProfileMatch validates its enum.
                    raise EpisodeManagerInputError("unsupported ProfileMatch status")

                processed[key] = (signature, created_episode_id)
                last_evaluated[base] = match.evaluated_at

                if len(processed) > self._max_processed_matches:
                    raise EpisodeManagerCapacityError(
                        "processed-match idempotency capacity reached"
                    )

            self._episodes = episodes
            self._active = active
            self._processed = processed
            self._last_evaluated = last_evaluated

            active_snapshot = self._active_snapshot(self._episodes, self._active)
            return EpisodeUpdateResult(
                created=tuple(created),
                reused=tuple(reused),
                transitioned=tuple(transitioned),
                indeterminate_match_ids=tuple(indeterminate_ids),
                no_match_ids=tuple(no_match_ids),
                active_episodes=active_snapshot,
            )

    def open_or_update(
        self,
        appraisal_result: AppraisalRunResult,
        matches: Iterable[ProfileMatch],
    ) -> EpisodeUpdateResult:
        """P15 contract name for :meth:`process`; semantics are identical."""
        return self.process(appraisal_result, matches)

    def transition(
        self,
        episode_id: str,
        to_state: EpisodeState,
        *,
        changed_at: datetime,
        reason_code: str,
    ) -> EmotionEpisode:
        """Explicitly resolve or supersede an active episode; no implicit timer."""
        if not isinstance(episode_id, str) or not episode_id:
            raise EpisodeManagerInputError("episode_id must be non-empty text")
        if to_state not in (EpisodeState.RESOLVED, EpisodeState.SUPERSEDED):
            raise EpisodeManagerInputError(
                "EpisodeManager only permits RESOLVED or SUPERSEDED transitions"
            )
        with self._lock:
            current = self._episodes.get(episode_id)
            if current is None:
                raise EpisodeManagerInputError("episode_id is not managed by this instance")
            if current.state is not EpisodeState.ACTIVE:
                raise EpisodeManagerInputError("only an active managed episode can transition")
            updated = transition_episode(
                current,
                to_state,
                changed_at=changed_at,
                reason_code=reason_code,
            )
            base = (
                updated.event_id,
                self._profile_identity(updated, "profile_id"),
                self._profile_identity(updated, "profile_version"),
            )
            self._episodes = {**self._episodes, episode_id: updated}
            self._active = dict(self._active)
            self._active.pop(base, None)
            self._last_evaluated = dict(self._last_evaluated)
            previous_time = self._last_evaluated.get(base)
            if previous_time is None or updated.updated_at > previous_time:
                self._last_evaluated[base] = updated.updated_at
            return updated

    @staticmethod
    def _profile_identity(episode: EmotionEpisode, name: str) -> str:
        for component in episode.components:
            if (
                component.kind is EpisodeComponentKind.CONTEXT
                and component.name == "profile_match"
            ):
                value = component.value
                if name == "profile_id":
                    return value["profile_id"]
                if name == "profile_version":
                    return value["profile_version"]
        raise EpisodeManagerInputError(
            "managed episode is missing its ProfileMatch identity component"
        )

    @staticmethod
    def _matches_profile(
        episode: EmotionEpisode,
        profile_id: str | None,
        profile_version: str | None,
    ) -> bool:
        if profile_id is None and profile_version is None:
            return True
        identity = next(
            (
                item.value
                for item in episode.components
                if (
                    item.kind is EpisodeComponentKind.CONTEXT
                    and item.name == "profile_match"
                )
            ),
            None,
        )
        if identity is None:
            return False
        return (
            profile_id is None or identity["profile_id"] == profile_id
        ) and (
            profile_version is None or identity["profile_version"] == profile_version
        )

    @staticmethod
    def _active_snapshot(
        episodes: dict[str, EmotionEpisode],
        active: dict[_BaseKey, str],
    ) -> tuple[EmotionEpisode, ...]:
        return tuple(
            sorted(
                (episodes[episode_id] for episode_id in active.values()),
                key=lambda item: (item.created_at, item.episode_id),
            )
        )


__all__ = [
    "EPISODE_MANAGER_ID",
    "EPISODE_MANAGER_ALGORITHM_VERSION",
    "MAX_PROCESSED_MATCHES",
    "MAX_MANAGER_BATCH_MATCHES",
    "EpisodeManagerError",
    "EpisodeManagerInputError",
    "EpisodeManagerCapacityError",
    "EpisodeManagerStaleUpdateError",
    "EpisodeManagerIdempotencyConflictError",
    "EpisodeUpdateResult",
    "EpisodeManager",
]
