"""Synthetic tests for I11 typed emotion-episode component enrichment."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    AffectAxisKind,
    AffectAxisValue,
    AffectiveEvent,
    AppraisalCondition,
    ConditionEvaluation,
    ConditionResultStatus,
    CoreAffectState,
    EmotionProfile,
    EpisodeComponentKind,
    EpisodeManager,
    EpisodeManagerIdempotencyConflictError,
    EpisodeManagerInputError,
    EventProvenance,
    EvidencePolicy,
    EvidenceStatus,
    MoodDynamics,
    MoodDynamicsConfig,
    MotivationalTendency,
    NumericScale,
    ProfileCondition,
    ProfileConditionOperator,
    ProfileMatch,
    ProfileMatchStatus,
    TendencyKind,
    build_payload_appraisal_engine,
)
from hea.efes.core.motivation import MOTIVATION_ALGORITHM_VERSION


NOW = datetime(2026, 12, 28, 18, 0, tzinfo=timezone.utc)


def make_appraisal_result():
    event = AffectiveEvent(
        event_id="event:i11",
        event_type="task.progress",
        source="fixture.i11",
        occurred_at=NOW,
        received_at=NOW,
        payload={
            "appraisal": {
                "goal_relevance": 0.8,
                "goal_congruence": 0.4,
                "agency_attribution": "system",
                "expected_consequences": {"effects": [{"kind": "progress"}]},
            }
        },
        provenance=EventProvenance(
            "fixture.i11", "synthetic", ("source:i11-event",)
        ),
    )
    return build_payload_appraisal_engine().evaluate(event, evaluated_at=NOW)


def make_match(appraisal):
    profile = appraisal.profile
    evaluation = ConditionEvaluation(
        condition_id="condition:i11-goal",
        dimension="goal_relevance",
        result=ConditionResultStatus.SATISFIED,
        evidence_status=EvidenceStatus.DERIVED,
        required=True,
        source_refs=(profile.event_id, profile.profile_id, "source:i11-goal"),
    )
    return ProfileMatch(
        match_id="match:i11",
        profile_id="profile:i11",
        profile_version="1.0.0",
        event_id=profile.event_id,
        appraisal_profile_id=profile.profile_id,
        evaluated_at=NOW,
        required_dimensions=("goal_relevance",),
        optional_dimensions=(),
        unknown_required_dimensions=(),
        condition_results=(evaluation,),
        coverage=1.0,
        match_status=ProfileMatchStatus.MATCH,
        evidence_status=EvidenceStatus.DERIVED,
        source_refs=(profile.event_id, profile.profile_id, "source:i11-goal", "source:i11-match"),
        provenance=EventProvenance(
            "efes.profile.i11", "synthetic_match", ("source:i11-match",)
        ),
        correlation_id="correlation:i11",
    )


def make_profile():
    return EmotionProfile(
        profile_id="profile:i11",
        name="Experimental progress pattern",
        version="1.0.0",
        description="A test-only descriptive profile.",
        required_dimensions=("goal_relevance",),
        conditions=(
            ProfileCondition(
                condition_id="condition:i11-goal",
                dimension="goal_relevance",
                operator=ProfileConditionOperator.GREATER_OR_EQUAL,
                expected=0.5,
                required=True,
                scale=NumericScale(0.0, 1.0),
            ),
        ),
        valid_event_types=("task.progress",),
        component_template={
            "components": {
                "kind": "appraisal_pattern",
                "label": "goal_progress",
                "labels": ["progress", "synthetic"],
            }
        },
        created_by="hea.tests",
        evidence_policy=EvidencePolicy(
            allowed_statuses=(
                EvidenceStatus.OBSERVED,
                EvidenceStatus.DERIVED,
                EvidenceStatus.INFERRED,
            ),
            minimum_provenance_refs=1,
        ),
        foundation_refs=("foundation:i11-model",),
        created_at=NOW,
    )


def make_core_affect(value=0.35):
    return CoreAffectState(
        state_id="core-affect:i11",
        source_event_id="event:i11",
        observed_at=NOW,
        valence=AffectAxisValue(
            AffectAxisKind.VALENCE,
            value,
            EvidenceStatus.DERIVED,
            0.8,
            ("source:i11-valence",),
        ),
        arousal=AffectAxisValue(
            AffectAxisKind.AROUSAL,
            None,
            EvidenceStatus.UNKNOWN,
            None,
            (),
        ),
    )


def make_mood():
    dynamics = MoodDynamics(MoodDynamicsConfig(
        config_id="mood:i11-config",
        version="1",
        baseline_valence=0.0,
        baseline_arousal=0.2,
        valence_time_constant_seconds=30.0,
        arousal_time_constant_seconds=45.0,
    ))
    return dynamics.initialize(
        initialized_at=NOW - timedelta(seconds=2),
        mood_id="mood:i11",
    )


def make_tendency(match, episode_id):
    return MotivationalTendency(
        tendency_id="tendency:i11",
        kind=TendencyKind.EXPLORE,
        priority=0.7,
        urgency=0.3,
        evidence_status=EvidenceStatus.DERIVED,
        rule_id="rule:i11-explore",
        rule_version="1.0.0",
        episode_id=episode_id,
        event_id=match.event_id,
        appraisal_profile_id=match.appraisal_profile_id,
        source_dimensions=("goal_relevance",),
        provenance=("source:i11-motivation",),
        created_at=NOW,
        expires_at=NOW + timedelta(minutes=5),
        algorithm_version=MOTIVATION_ALGORITHM_VERSION,
    )


class EmotionComponentEnrichmentTests(unittest.TestCase):
    def setUp(self):
        self.appraisal = make_appraisal_result()
        self.match = make_match(self.appraisal)
        self.profile = make_profile()

    def create_enriched(self, *, core_affect=None, mood_state=None, tendencies=()):
        return EpisodeManager().process(
            self.appraisal,
            (self.match,),
            profile_catalog=(self.profile,),
            event_type="task.progress",
            core_affect=core_affect,
            mood_state=mood_state,
            motivational_tendencies=tendencies,
        ).created[0]

    def test_profile_component_template_is_materialized_as_declarative_context(self):
        episode = self.create_enriched()
        component = next(item for item in episode.components if item.name == "profile_template")
        self.assertIs(component.kind, EpisodeComponentKind.CONTEXT)
        self.assertEqual(component.value["profile_id"], self.profile.profile_id)
        self.assertEqual(component.value["profile_version"], self.profile.version)
        self.assertEqual(
            component.value["component_template"]["components"]["label"],
            "goal_progress",
        )
        self.assertIn("foundation:i11-model", component.provenance)
        self.assertNotIn("execution_capability", component.value)

    def test_core_affect_is_attached_as_two_separate_axes_and_preserves_unknown(self):
        episode = self.create_enriched(core_affect=make_core_affect())
        valence = next(item for item in episode.components if item.name == "core_affect_valence")
        arousal = next(item for item in episode.components if item.name == "core_affect_arousal")
        self.assertIs(valence.kind, EpisodeComponentKind.CORE_AFFECT)
        self.assertEqual(valence.value["value"], 0.35)
        self.assertIs(valence.status, EvidenceStatus.DERIVED)
        self.assertIs(arousal.status, EvidenceStatus.UNKNOWN)
        self.assertIsNone(arousal.value["value"])
        self.assertEqual(arousal.provenance, ())
        self.assertIsNone(arousal.confidence)

    def test_mood_is_labelled_as_background_technical_context(self):
        episode = self.create_enriched(mood_state=make_mood())
        component = next(
            item for item in episode.components if item.name == "mood_background_context"
        )
        self.assertIs(component.kind, EpisodeComponentKind.CONTEXT)
        self.assertEqual(component.value["model"], "background_dimensional_state")
        self.assertEqual(
            component.value["interpretation"],
            "engineering_state_not_subjective_feeling",
        )
        self.assertEqual(component.value["mood"]["mood_id"], "mood:i11")
        self.assertIn("mood:i11-config", component.provenance)

    def test_motivational_tendency_is_metadata_not_an_executable_action(self):
        episode_id = EpisodeManager.episode_id_for_match(self.match)
        tendency = make_tendency(self.match, episode_id)
        episode = self.create_enriched(tendencies=(tendency,))
        component = next(
            item for item in episode.components
            if item.kind is EpisodeComponentKind.MOTIVATIONAL_TENDENCY
        )
        self.assertEqual(component.value["kind"], "explore")
        self.assertEqual(component.value["priority"], 0.7)
        self.assertFalse(component.value["execution_capability"])

    def test_all_component_families_round_trip_without_losing_provenance(self):
        episode_id = EpisodeManager.episode_id_for_match(self.match)
        tendency = make_tendency(self.match, episode_id)
        episode = self.create_enriched(
            core_affect=make_core_affect(),
            mood_state=make_mood(),
            tendencies=(tendency,),
        )
        from hea.efes import EmotionEpisode
        restored = EmotionEpisode.from_dict(episode.to_dict())
        self.assertEqual(restored, episode)
        self.assertEqual(
            {item.name for item in restored.components},
            {item.name for item in episode.components},
        )

    def test_exact_replay_reuses_enriched_snapshot(self):
        manager = EpisodeManager()
        kwargs = {
            "profile_catalog": (self.profile,),
            "event_type": "task.progress",
            "core_affect": make_core_affect(),
        }
        first = manager.process(self.appraisal, (self.match,), **kwargs)
        second = manager.process(self.appraisal, (self.match,), **kwargs)
        self.assertEqual(len(first.created), 1)
        self.assertEqual(len(second.reused), 1)
        self.assertEqual(first.created[0], second.reused[0])

    def test_replay_with_changed_profile_template_is_an_idempotency_conflict(self):
        manager = EpisodeManager()
        manager.process(
            self.appraisal, (self.match,),
            profile_catalog=(self.profile,), event_type="task.progress",
        )
        changed_profile = replace(
            self.profile,
            component_template={"components": {"kind": "different_pattern"}},
        )
        with self.assertRaises(EpisodeManagerIdempotencyConflictError):
            manager.process(
                self.appraisal, (self.match,),
                profile_catalog=(changed_profile,), event_type="task.progress",
            )

    def test_replay_with_changed_core_affect_is_an_idempotency_conflict(self):
        manager = EpisodeManager()
        manager.process(
            self.appraisal, (self.match,), core_affect=make_core_affect(0.2)
        )
        with self.assertRaises(EpisodeManagerIdempotencyConflictError):
            manager.process(
                self.appraisal, (self.match,), core_affect=make_core_affect(0.6)
            )

    def test_profile_catalog_requires_matching_event_type_and_version(self):
        with self.assertRaises(EpisodeManagerInputError):
            EpisodeManager().process(
                self.appraisal, (self.match,),
                profile_catalog=(self.profile,), event_type="task.failure",
            )
        with self.assertRaises(EpisodeManagerInputError):
            EpisodeManager().process(
                self.appraisal, (self.match,),
                profile_catalog=(), event_type="task.progress",
            )

    def test_disabled_profile_cannot_be_materialized(self):
        disabled = replace(self.profile, enabled=False)
        with self.assertRaises(EpisodeManagerInputError):
            EpisodeManager().process(
                self.appraisal, (self.match,),
                profile_catalog=(disabled,), event_type="task.progress",
            )

    def test_future_core_affect_and_mood_states_are_rejected(self):
        with self.assertRaises(EpisodeManagerInputError):
            EpisodeManager().process(
                self.appraisal, (self.match,),
                core_affect=replace(make_core_affect(), observed_at=NOW + timedelta(seconds=1)),
            )
        future_mood = replace(make_mood(), updated_at=NOW + timedelta(seconds=1))
        with self.assertRaises(EpisodeManagerInputError):
            EpisodeManager().process(
                self.appraisal, (self.match,), mood_state=future_mood
            )

    def test_tendency_must_target_deterministic_episode_identity(self):
        tendency = make_tendency(self.match, "episode:wrong")
        with self.assertRaises(EpisodeManagerInputError):
            EpisodeManager().process(
                self.appraisal, (self.match,), motivational_tendencies=(tendency,)
            )

    def test_tendency_must_be_active_at_match_time(self):
        tendency = replace(
            make_tendency(self.match, EpisodeManager.episode_id_for_match(self.match)),
            created_at=NOW - timedelta(seconds=2),
            expires_at=NOW - timedelta(seconds=1),
        )
        with self.assertRaises(EpisodeManagerInputError):
            EpisodeManager().process(
                self.appraisal, (self.match,), motivational_tendencies=(tendency,)
            )

    def test_original_call_shape_remains_compatible(self):
        episode = EpisodeManager().process(self.appraisal, (self.match,)).created[0]
        self.assertEqual(len(episode.components), len(self.appraisal.profile.dimensions) + 1)
        self.assertFalse(any(item.name == "profile_template" for item in episode.components))


if __name__ == "__main__":
    unittest.main()
