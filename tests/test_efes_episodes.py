"""Synthetic tests for EFES P2 episode snapshots and lifecycle transitions."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    AffectiveEvent,
    EmotionEpisode,
    EpisodeComponent,
    EpisodeComponentKind,
    EpisodeError,
    EpisodeState,
    EpisodeTransition,
    EventProvenance,
    EvidenceStatus,
    build_payload_appraisal_engine,
    create_emotion_episode,
    transition_episode,
)


NOW = datetime(2026, 12, 27, 14, 0, tzinfo=timezone.utc)


def make_appraisal_result():
    event = AffectiveEvent(
        event_id="event:episode-001",
        event_type="appraisal.observation",
        source="fixture.episode",
        occurred_at=NOW,
        received_at=NOW,
        payload={
            "appraisal": {
                "goal_relevance": 0.7,
                "goal_congruence": -0.2,
                "agency_attribution": "system",
                "expected_consequences": {
                    "effects": [{"kind": "delay", "horizon": "short"}]
                },
            }
        },
        provenance=EventProvenance(
            origin="fixture.episode",
            method="synthetic",
            evidence_refs=("fixture:episode-source",),
        ),
    )
    return build_payload_appraisal_engine().evaluate(event, evaluated_at=NOW)


def make_episode(**overrides):
    result = create_emotion_episode(make_appraisal_result(), episode_id="episode:test-001")
    if not overrides:
        return result
    from dataclasses import replace
    return replace(result, **overrides)


class EpisodeComponentTests(unittest.TestCase):
    def test_component_is_typed_and_immutable(self):
        component = next(
            item for item in make_episode().components
            if item.name == "goal_relevance"
        )
        self.assertIs(component.kind, EpisodeComponentKind.APPRAISAL)
        self.assertEqual(component.value["name"], "goal_relevance")
        with self.assertRaises(TypeError):
            component.value["extra"] = 1

    def test_component_round_trip(self):
        component = make_episode().components[0]
        self.assertEqual(EpisodeComponent.from_dict(component.to_dict()), component)

    def test_component_rejects_unsafe_identifiers(self):
        with self.assertRaises(EpisodeError):
            EpisodeComponent(
                component_id="invalid id",
                kind=EpisodeComponentKind.APPRAISAL,
                name="goal_relevance",
                source_ref="profile:one",
                value={"value": 1},
                status=EvidenceStatus.DERIVED,
                confidence=None,
                provenance=("event:one",),
            )

    def test_component_rejects_invalid_confidence(self):
        with self.assertRaises(EpisodeError):
            EpisodeComponent(
                component_id="component:one",
                kind=EpisodeComponentKind.APPRAISAL,
                name="goal_relevance",
                source_ref="profile:one",
                value={"value": 1},
                status=EvidenceStatus.DERIVED,
                confidence=1.5,
                provenance=("event:one",),
            )

    def test_unknown_component_cannot_have_confidence(self):
        with self.assertRaises(EpisodeError):
            EpisodeComponent(
                component_id="component:unknown",
                kind=EpisodeComponentKind.APPRAISAL,
                name="goal_relevance",
                source_ref="profile:one",
                value={"value": None},
                status=EvidenceStatus.UNKNOWN,
                confidence=0.0,
                provenance=(),
            )

    def test_component_value_size_is_bounded(self):
        with self.assertRaises(EpisodeError):
            EpisodeComponent(
                component_id="component:large",
                kind=EpisodeComponentKind.CONTEXT,
                name="large_context",
                source_ref="profile:one",
                value={"content": "x" * 9000},
                status=EvidenceStatus.OBSERVED,
                confidence=1.0,
                provenance=("event:one",),
            )

    def test_component_rejects_non_json_value(self):
        with self.assertRaises(EpisodeError):
            EpisodeComponent(
                component_id="component:bad",
                kind=EpisodeComponentKind.CONTEXT,
                name="bad_context",
                source_ref="profile:one",
                value={"content": object()},
                status=EvidenceStatus.OBSERVED,
                confidence=1.0,
                provenance=("event:one",),
            )


class EmotionEpisodeTests(unittest.TestCase):
    def test_episode_is_created_from_appraisal_result(self):
        result = make_appraisal_result()
        episode = create_emotion_episode(result, episode_id="episode:created", created_at=NOW)
        self.assertEqual(episode.event_id, result.profile.event_id)
        self.assertEqual(episode.appraisal_profile_id, result.profile.profile_id)
        self.assertEqual(episode.appraisal_schema_id, result.schema_id)
        self.assertEqual(episode.appraisal_schema_version, result.schema_version)
        self.assertIs(episode.state, EpisodeState.ACTIVE)

    def test_episode_contains_every_appraisal_dimension(self):
        result = make_appraisal_result()
        episode = create_emotion_episode(result, episode_id="episode:all-dimensions")
        self.assertEqual(len(episode.components), len(result.profile.dimensions))
        self.assertEqual(
            {item.name for item in episode.components},
            set(result.profile.dimensions),
        )

    def test_unknown_appraisal_dimensions_are_preserved(self):
        episode = make_episode()
        unknown = next(item for item in episode.components if item.name == "novelty")
        self.assertIs(unknown.status, EvidenceStatus.UNKNOWN)
        self.assertEqual(unknown.value["value"], None)

    def test_episode_components_link_to_source_profile(self):
        episode = make_episode()
        self.assertTrue(
            all(item.source_ref == episode.appraisal_profile_id for item in episode.components)
        )

    def test_episode_uses_deterministic_clock_when_supplied(self):
        episode = make_episode()
        self.assertEqual(episode.created_at, NOW)
        self.assertEqual(episode.updated_at, NOW)

    def test_episode_round_trip(self):
        episode = make_episode()
        self.assertEqual(EmotionEpisode.from_dict(episode.to_dict()), episode)

    def test_episode_rejects_additional_serialized_fields(self):
        data = make_episode().to_dict()
        data["untrusted"] = "extra"
        with self.assertRaises(EpisodeError):
            type(make_episode()).from_dict(data)

    def test_episode_rejects_naive_timestamps(self):
        episode = make_episode()
        from dataclasses import replace
        with self.assertRaises(EpisodeError):
            replace(episode, created_at=datetime(2026, 12, 27, 14, 0))

    def test_episode_rejects_duplicate_component_ids(self):
        episode = make_episode()
        with self.assertRaises(EpisodeError):
            from dataclasses import replace
            replace(episode, components=(episode.components[0], episode.components[0]))

    def test_episode_rejects_updated_time_before_creation(self):
        episode = make_episode()
        with self.assertRaises(EpisodeError):
            from dataclasses import replace
            replace(episode, updated_at=NOW - timedelta(seconds=1))

    def test_episode_requires_typed_components(self):
        episode = make_episode()
        with self.assertRaises(EpisodeError):
            from dataclasses import replace
            replace(episode, components=())

    def test_episode_component_count_is_bounded(self):
        episode = make_episode()
        template = episode.components[0]
        components = tuple(
            EpisodeComponent(
                component_id=f"component:{i}",
                kind=template.kind,
                name=f"dimension_{i}",
                source_ref=template.source_ref,
                value={"value": i},
                status=EvidenceStatus.DERIVED,
                confidence=None,
                provenance=("event:episode-001",),
            )
            for i in range(65)
        )
        with self.assertRaises(EpisodeError):
            from dataclasses import replace
            replace(episode, components=components)

    def test_create_episode_rejects_wrong_input(self):
        with self.assertRaises(TypeError):
            create_emotion_episode("not appraisal")

    def test_episode_serialization_requires_json_arrays(self):
        data = make_episode().to_dict()
        data["components"] = "not-an-array"
        with self.assertRaises(EpisodeError):
            type(make_episode()).from_dict(data)


class EpisodeLifecycleTests(unittest.TestCase):
    def test_active_episode_can_be_resolved(self):
        episode = make_episode()
        resolved = transition_episode(
            episode,
            EpisodeState.RESOLVED,
            changed_at=NOW + timedelta(seconds=5),
            reason_code="event:completed",
        )
        self.assertIs(resolved.state, EpisodeState.RESOLVED)
        self.assertEqual(len(resolved.transitions), 1)
        self.assertIs(resolved.transitions[0].from_state, EpisodeState.ACTIVE)

    def test_active_episode_can_be_superseded(self):
        superseded = transition_episode(
            make_episode(),
            EpisodeState.SUPERSEDED,
            changed_at=NOW + timedelta(seconds=2),
            reason_code="event:updated",
        )
        self.assertIs(superseded.state, EpisodeState.SUPERSEDED)

    def test_transition_keeps_original_episode_immutable(self):
        original = make_episode()
        resolved = transition_episode(
            original,
            EpisodeState.RESOLVED,
            changed_at=NOW + timedelta(seconds=1),
            reason_code="event:done",
        )
        self.assertIs(original.state, EpisodeState.ACTIVE)
        self.assertIs(resolved.state, EpisodeState.RESOLVED)

    def test_terminal_episode_cannot_transition_again(self):
        resolved = transition_episode(
            make_episode(),
            EpisodeState.RESOLVED,
            changed_at=NOW + timedelta(seconds=1),
            reason_code="event:done",
        )
        with self.assertRaises(EpisodeError):
            transition_episode(
                resolved,
                EpisodeState.SUPERSEDED,
                changed_at=NOW + timedelta(seconds=2),
                reason_code="event:replace",
            )

    def test_active_to_active_is_not_a_transition(self):
        with self.assertRaises(EpisodeError):
            transition_episode(
                make_episode(),
                EpisodeState.ACTIVE,
                changed_at=NOW + timedelta(seconds=1),
                reason_code="event:no-op",
            )

    def test_transition_rejects_naive_timestamp(self):
        with self.assertRaises(EpisodeError):
            transition_episode(
                make_episode(),
                EpisodeState.RESOLVED,
                changed_at=datetime(2026, 12, 27, 14, 0),
                reason_code="event:done",
            )

    def test_transition_timestamp_cannot_go_backwards(self):
        with self.assertRaises(EpisodeError):
            transition_episode(
                make_episode(),
                EpisodeState.RESOLVED,
                changed_at=NOW - timedelta(seconds=1),
                reason_code="event:done",
            )

    def test_transition_requires_safe_reason_code(self):
        with self.assertRaises(EpisodeError):
            transition_episode(
                make_episode(),
                EpisodeState.RESOLVED,
                changed_at=NOW + timedelta(seconds=1),
                reason_code="raw user text is not a safe ID",
            )

    def test_transition_round_trip(self):
        episode = transition_episode(
            make_episode(),
            EpisodeState.RESOLVED,
            changed_at=NOW + timedelta(seconds=1),
            reason_code="event:done",
        )
        self.assertEqual(type(episode).from_dict(episode.to_dict()), episode)

    def test_episode_rejects_discontinuous_transition_history(self):
        episode = make_episode()
        first = EpisodeTransition(
            episode.episode_id,
            EpisodeState.ACTIVE,
            EpisodeState.RESOLVED,
            NOW + timedelta(seconds=1),
            "event:done",
        )
        second = EpisodeTransition(
            episode.episode_id,
            EpisodeState.ACTIVE,
            EpisodeState.SUPERSEDED,
            NOW + timedelta(seconds=2),
            "event:replace",
        )
        with self.assertRaises(EpisodeError):
            from dataclasses import replace
            replace(
                episode,
                state=EpisodeState.SUPERSEDED,
                updated_at=NOW + timedelta(seconds=2),
                transitions=(first, second),
            )

    def test_episode_rejects_transition_for_different_episode(self):
        episode = make_episode()
        wrong = EpisodeTransition(
            "episode:other",
            EpisodeState.ACTIVE,
            EpisodeState.RESOLVED,
            NOW + timedelta(seconds=1),
            "event:done",
        )
        with self.assertRaises(EpisodeError):
            from dataclasses import replace
            replace(
                episode,
                state=EpisodeState.RESOLVED,
                updated_at=NOW + timedelta(seconds=1),
                transitions=(wrong,),
            )

    def test_transition_list_is_bounded(self):
        episode = make_episode()
        transitions = tuple(
            EpisodeTransition(
                episode.episode_id,
                EpisodeState.ACTIVE,
                EpisodeState.RESOLVED,
                NOW + timedelta(seconds=i + 1),
                f"event:reason-{i}",
            )
            for i in range(33)
        )
        with self.assertRaises(EpisodeError):
            from dataclasses import replace
            replace(
                episode,
                state=EpisodeState.RESOLVED,
                updated_at=NOW + timedelta(seconds=33),
                transitions=transitions,
            )


if __name__ == "__main__":
    unittest.main()
