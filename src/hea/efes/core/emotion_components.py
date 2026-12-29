"""Typed materialization of approved EFES episode context.

This module attaches reviewed profile templates and caller-supplied affective
snapshots to an immutable EmotionEpisode. It never interprets free-form text,
infers a person's private state, or executes the declarative template.
"""
from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
import re
from typing import Iterable

from .affect import CoreAffectState
from .contracts import EvidenceStatus
from .episodes import (
    EmotionEpisode,
    EpisodeComponent,
    EpisodeComponentKind,
    EpisodeError,
)
from .mood import MoodState
from .motivation import MotivationalTendency
from .profiles import ProfileDefinition, ProfileMatch, ProfileMatchStatus


_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
MAX_EPISODE_TENDENCIES = 16
EMOTION_COMPONENTS_ALGORITHM_VERSION = "efes-emotion-components-v1"


class EmotionComponentMaterializationError(ValueError):
    """Raised when supplied episode context cannot be safely materialized."""


def _component_id(kind: str, *parts: str) -> str:
    digest = sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:32]
    return f"component:{kind}:{digest}"


def _refs(values: Iterable[str]) -> tuple[str, ...]:
    result = tuple(dict.fromkeys(values))
    if any(not isinstance(item, str) or not _SAFE_ID.fullmatch(item) for item in result):
        raise EmotionComponentMaterializationError("component references must be safe identifiers")
    return result


def _profile_component(profile: ProfileDefinition, match: ProfileMatch) -> EpisodeComponent:
    if profile.profile_id != match.profile_id or profile.version != match.profile_version:
        raise EmotionComponentMaterializationError("profile definition does not match ProfileMatch")
    if profile.created_at > match.evaluated_at:
        raise EmotionComponentMaterializationError("profile definition postdates its evaluation")
    provenance = (
        ()
        if match.evidence_status is EvidenceStatus.UNKNOWN
        else _refs((*match.source_refs, *profile.foundation_refs))
    )
    return EpisodeComponent(
        component_id=_component_id("profile-template", profile.profile_id, profile.version, match.match_id),
        kind=EpisodeComponentKind.CONTEXT,
        name="profile_template",
        source_ref=profile.profile_id,
        value={
            "profile_id": profile.profile_id,
            "profile_version": profile.version,
            "profile_name": profile.name,
            "profile_schema_version": profile.schema_version,
            "component_template": profile.component_template,
            "foundation_refs": list(profile.foundation_refs),
            "evaluated_at": match.evaluated_at.isoformat(),
            "materializer_version": EMOTION_COMPONENTS_ALGORITHM_VERSION,
        },
        status=match.evidence_status,
        confidence=None,
        provenance=provenance,
    )


def _core_affect_components(state: CoreAffectState, episode: EmotionEpisode) -> tuple[EpisodeComponent, ...]:
    if state.source_event_id != episode.event_id:
        raise EmotionComponentMaterializationError("CoreAffectState belongs to a different event")
    if state.observed_at > episode.created_at:
        raise EmotionComponentMaterializationError("CoreAffectState cannot postdate the episode")
    result = []
    for axis in (state.valence, state.arousal):
        result.append(EpisodeComponent(
            component_id=_component_id("core-affect", state.state_id, axis.axis.value),
            kind=EpisodeComponentKind.CORE_AFFECT,
            name=f"core_affect_{axis.axis.value}",
            source_ref=state.state_id,
            value={
                "state_id": state.state_id,
                "source_event_id": state.source_event_id,
                "observed_at": state.observed_at.isoformat(),
                "axis": axis.axis.value,
                "value": axis.value,
                "evidence_status": axis.status.value,
                "confidence": axis.confidence,
                "algorithm_version": state.algorithm_version,
                "schema_version": state.schema_version,
            },
            status=axis.status,
            confidence=axis.confidence,
            provenance=axis.provenance,
        ))
    return tuple(result)


def _mood_component(state: MoodState, episode: EmotionEpisode) -> EpisodeComponent:
    if state.updated_at > episode.created_at:
        raise EmotionComponentMaterializationError("MoodState cannot postdate the episode")
    provenance = _refs((state.mood_id, state.config_id, *state.source_event_ids))
    return EpisodeComponent(
        component_id=_component_id("mood-context", state.mood_id, str(state.revision)),
        kind=EpisodeComponentKind.CONTEXT,
        name="mood_background_context",
        source_ref=state.mood_id,
        value={
            "model": "background_dimensional_state",
            "mood": state.to_dict(),
            "interpretation": "engineering_state_not_subjective_feeling",
            "materializer_version": EMOTION_COMPONENTS_ALGORITHM_VERSION,
        },
        status=EvidenceStatus.DERIVED,
        confidence=None,
        provenance=provenance,
    )


def _tendency_component(
    tendency: MotivationalTendency,
    episode: EmotionEpisode,
) -> EpisodeComponent:
    if (
        tendency.episode_id != episode.episode_id
        or tendency.event_id != episode.event_id
        or tendency.appraisal_profile_id != episode.appraisal_profile_id
    ):
        raise EmotionComponentMaterializationError("motivational tendency targets a different episode")
    if not tendency.is_valid_at(episode.created_at):
        raise EmotionComponentMaterializationError("motivational tendency is not active at episode creation")
    provenance = (
        ()
        if tendency.evidence_status is EvidenceStatus.UNKNOWN
        else tendency.provenance
    )
    return EpisodeComponent(
        component_id=_component_id("motivation", tendency.tendency_id),
        kind=EpisodeComponentKind.MOTIVATIONAL_TENDENCY,
        name=f"tendency_{tendency.kind.value}",
        source_ref=tendency.tendency_id,
        value={
            "tendency_id": tendency.tendency_id,
            "kind": tendency.kind.value,
            "priority": tendency.priority,
            "urgency": tendency.urgency,
            "rule_id": tendency.rule_id,
            "rule_version": tendency.rule_version,
            "created_at": tendency.created_at.isoformat(),
            "expires_at": tendency.expires_at.isoformat(),
            "source_dimensions": list(tendency.source_dimensions),
            "algorithm_version": tendency.algorithm_version,
            "schema_version": tendency.schema_version,
            "execution_capability": False,
        },
        status=tendency.evidence_status,
        confidence=None,
        provenance=provenance,
    )


def materialize_episode_components(
    episode: EmotionEpisode,
    match: ProfileMatch,
    *,
    profile: ProfileDefinition | None = None,
    core_affect: CoreAffectState | None = None,
    mood_state: MoodState | None = None,
    motivational_tendencies: tuple[MotivationalTendency, ...] | list[MotivationalTendency] = (),
) -> EmotionEpisode:
    """Return an enriched immutable episode using only explicitly supplied sources."""
    if not isinstance(episode, EmotionEpisode) or not isinstance(match, ProfileMatch):
        raise TypeError("episode and match must be validated EFES objects")
    if episode.state.value != "active":
        raise EmotionComponentMaterializationError("only active episodes can be enriched")
    if episode.event_id != match.event_id or episode.appraisal_profile_id != match.appraisal_profile_id:
        raise EmotionComponentMaterializationError("episode and match identities do not agree")
    if match.match_status is not ProfileMatchStatus.MATCH:
        raise EmotionComponentMaterializationError("only MATCH results can create enriched episodes")
    if episode.created_at != match.evaluated_at:
        raise EmotionComponentMaterializationError("episode creation time must equal match evaluation time")
    if profile is not None and not isinstance(profile, ProfileDefinition):
        raise TypeError("profile must be a ProfileDefinition or None")
    if core_affect is not None and not isinstance(core_affect, CoreAffectState):
        raise TypeError("core_affect must be CoreAffectState or None")
    if mood_state is not None and not isinstance(mood_state, MoodState):
        raise TypeError("mood_state must be MoodState or None")
    if not isinstance(motivational_tendencies, (tuple, list)):
        raise TypeError("motivational_tendencies must be a tuple or list")
    tendencies = tuple(motivational_tendencies)
    if len(tendencies) > MAX_EPISODE_TENDENCIES:
        raise EmotionComponentMaterializationError(
            f"at most {MAX_EPISODE_TENDENCIES} motivational tendencies may be attached"
        )
    if any(not isinstance(item, MotivationalTendency) for item in tendencies):
        raise TypeError("motivational_tendencies must contain MotivationalTendency objects")
    tendency_ids = tuple(item.tendency_id for item in tendencies)
    if len(tendency_ids) != len(set(tendency_ids)):
        raise EmotionComponentMaterializationError("duplicate motivational tendency IDs")

    try:
        additions: list[EpisodeComponent] = []
        if profile is not None:
            additions.append(_profile_component(profile, match))
        if core_affect is not None:
            additions.extend(_core_affect_components(core_affect, episode))
        if mood_state is not None:
            additions.append(_mood_component(mood_state, episode))
        additions.extend(
            _tendency_component(item, episode)
            for item in sorted(tendencies, key=lambda value: value.tendency_id)
        )
        combined = (*episode.components, *additions)
        return replace(episode, components=combined)
    except EpisodeError as exc:
        raise EmotionComponentMaterializationError(
            "enriched episode exceeds an existing component contract"
        ) from exc
