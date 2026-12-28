"""P9 synthetic evaluation matrix for EFES repeatability and stability."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    AffectAxisKind,
    AffectAxisValue,
    AffectiveEvent,
    AppraisalCondition,
    ArbitrationPolicy,
    ConditionOperator,
    CoreAffectState,
    EmotionGraph,
    EventProvenance,
    EvidenceStatus,
    MoodDynamics,
    MoodDynamicsConfig,
    MotivationalEngine,
    ProposalInbox,
    ProposalInboxConfig,
    ProposalReviewStatus,
    TendencyArbitrator,
    TendencyKind,
    TendencyRule,
    build_payload_appraisal_engine,
    create_emotion_episode,
)


NOW = datetime(2026, 12, 27, 20, 0, tzinfo=timezone.utc)


def make_event(event_id: str = "event:evaluation", *, novelty: float | None = 0.9):
    appraisal = {}
    if novelty is not None:
        appraisal["novelty"] = novelty
    return AffectiveEvent(
        event_id=event_id,
        event_type="appraisal.observation",
        source="evaluation.synthetic",
        occurred_at=NOW,
        received_at=NOW,
        payload={"appraisal": appraisal},
        provenance=EventProvenance(
            "evaluation.synthetic",
            "synthetic",
            (f"fixture:{event_id}",),
        ),
    )


def make_result(*, ttl: float = 30.0, event_id: str = "event:evaluation"):
    event = make_event(event_id)
    appraisal = build_payload_appraisal_engine().evaluate(event, evaluated_at=NOW)
    episode = create_emotion_episode(
        appraisal, episode_id=f"episode:{event_id.split(':')[-1]}"
    )
    rule = TendencyRule(
        rule_id="rule:evaluation",
        version="1",
        kind=TendencyKind.REVIEW,
        conditions=(
            AppraisalCondition(
                "novelty", ConditionOperator.GREATER_THAN_OR_EQUAL, 0.5
            ),
        ),
        priority=0.7,
        urgency=0.4,
        ttl_seconds=ttl,
    )
    run = MotivationalEngine((rule,)).evaluate(
        appraisal.profile, episode, evaluated_at=NOW + timedelta(seconds=1)
    )
    return TendencyArbitrator(
        ArbitrationPolicy("policy:evaluation", "1", ())
    ).arbitrate(run, evaluated_at=NOW + timedelta(seconds=2))


def axis(kind: AffectAxisKind, value: float | None, *, unknown: bool = False):
    if unknown:
        return AffectAxisValue(kind, None, EvidenceStatus.UNKNOWN, None, ())
    return AffectAxisValue(
        kind, value, EvidenceStatus.OBSERVED, 0.9, (f"evaluation:{kind.value}",)
    )


def make_affect(index: int, *, valence: float, arousal: float):
    observed_at = NOW + timedelta(seconds=(index * 2) - 1)
    return CoreAffectState(
        state_id=f"core-affect:evaluation-{index}",
        source_event_id=f"event:evaluation-{index}",
        observed_at=observed_at,
        valence=axis(AffectAxisKind.VALENCE, valence),
        arousal=axis(AffectAxisKind.AROUSAL, arousal),
    )


def mood_config(
    config_id: str,
    *,
    valence_tau: float = 5.0,
    arousal_tau: float = 10.0,
    max_elapsed: float = 4.0,
) -> MoodDynamicsConfig:
    return MoodDynamicsConfig(
        config_id=config_id,
        version="1",
        baseline_valence=0.0,
        baseline_arousal=0.2,
        valence_time_constant_seconds=valence_tau,
        arousal_time_constant_seconds=arousal_tau,
        max_elapsed_seconds=max_elapsed,
    )


class EFESSyntheticEvaluationTests(unittest.TestCase):
    def test_end_to_end_synthetic_pipeline_is_repeatable(self):
        first = make_result()
        second = make_result()
        self.assertEqual(first.policy_id, second.policy_id)
        self.assertEqual(first.policy_version, second.policy_version)
        self.assertEqual(first.event_id, second.event_id)
        self.assertEqual(first.episode_id, second.episode_id)
        self.assertEqual(len(first.selected), 1)
        self.assertEqual(len(second.selected), 1)
        self.assertEqual(
            (
                first.selected[0].kind,
                first.selected[0].priority,
                first.selected[0].urgency,
                first.selected[0].expires_at - first.evaluated_at,
            ),
            (
                second.selected[0].kind,
                second.selected[0].priority,
                second.selected[0].urgency,
                second.selected[0].expires_at - second.evaluated_at,
            ),
        )
        # Profile and tendency IDs include generated lineage identifiers;
        # functional outputs must match even when those IDs differ.

    def test_missing_appraisal_data_remains_unknown(self):
        result = build_payload_appraisal_engine().evaluate(
            make_event("event:missing", novelty=None),
            evaluated_at=NOW,
        )
        novelty = result.profile.dimensions["novelty"]
        self.assertIs(novelty.status, EvidenceStatus.UNKNOWN)
        self.assertIsNone(novelty.value)

    def test_graph_snapshots_preserve_concurrent_episodes_immutably(self):
        appraisal_engine = build_payload_appraisal_engine()
        episode_one = create_emotion_episode(
            appraisal_engine.evaluate(make_event("event:one"), evaluated_at=NOW),
            episode_id="episode:one",
        )
        episode_two = create_emotion_episode(
            appraisal_engine.evaluate(make_event("event:two"), evaluated_at=NOW),
            episode_id="episode:two",
        )
        empty = EmotionGraph.create(created_at=NOW, graph_id="graph:evaluation")
        one = empty.add_episode(
            episode_one, added_at=NOW + timedelta(seconds=1)
        )
        two = one.add_episode(
            episode_two, added_at=NOW + timedelta(seconds=2)
        )
        self.assertEqual(len(empty.episodes), 0)
        self.assertEqual(len(one.episodes), 1)
        self.assertEqual(len(two.episodes), 2)
        self.assertEqual(two.revision, 3)

    def test_unknown_affect_does_not_fabricate_neutral_mood(self):
        dynamics = MoodDynamics(mood_config("mood:unknown"))
        initial = dynamics.initialize(initialized_at=NOW, mood_id="mood:unknown-state")
        unknown = CoreAffectState(
            state_id="core-affect:unknown",
            source_event_id="event:unknown",
            observed_at=NOW + timedelta(seconds=1),
            valence=axis(AffectAxisKind.VALENCE, None, unknown=True),
            arousal=axis(AffectAxisKind.AROUSAL, None, unknown=True),
        )
        result = dynamics.update(
            initial, unknown, updated_at=NOW + timedelta(seconds=2)
        )
        self.assertIs(result.state, initial)
        self.assertEqual(result.updated_axes, ())
        self.assertEqual(
            set(result.skipped_unknown_axes),
            {AffectAxisKind.VALENCE, AffectAxisKind.AROUSAL},
        )

    def test_mood_response_is_monotonic_toward_a_fixed_target(self):
        dynamics = MoodDynamics(mood_config("mood:monotonic"))
        state = dynamics.initialize(initialized_at=NOW, mood_id="mood:monotonic-state")
        previous_error = 1.0
        for index in range(1, 21):
            observation = make_affect(index, valence=0.8, arousal=0.9)
            state = dynamics.update(
                state,
                observation,
                updated_at=NOW + timedelta(seconds=index * 2),
            ).state
            error = abs(0.8 - state.valence)
            self.assertLessEqual(error, previous_error + 1e-12)
            previous_error = error
            self.assertGreaterEqual(state.valence, -1.0)
            self.assertLessEqual(state.valence, 1.0)
            self.assertGreaterEqual(state.arousal, 0.0)
            self.assertLessEqual(state.arousal, 1.0)

    def test_axis_parameter_ablation_does_not_cross_couple(self):
        fast_valence = MoodDynamics(
            mood_config("mood:fast-v", valence_tau=2, arousal_tau=10, max_elapsed=15)
        )
        slow_valence = MoodDynamics(
            mood_config("mood:slow-v", valence_tau=20, arousal_tau=10, max_elapsed=15)
        )
        fast_initial = fast_valence.initialize(initialized_at=NOW, mood_id="mood:fast-state")
        slow_initial = slow_valence.initialize(initialized_at=NOW, mood_id="mood:slow-state")
        observation = make_affect(1, valence=0.9, arousal=0.8)
        update_time = NOW + timedelta(seconds=10)
        fast = fast_valence.update(fast_initial, observation, updated_at=update_time).state
        slow = slow_valence.update(slow_initial, observation, updated_at=update_time).state
        self.assertNotEqual(fast.valence, slow.valence)
        self.assertAlmostEqual(fast.arousal, slow.arousal, places=12)

    def test_mood_state_remains_bounded_under_alternating_extreme_inputs(self):
        dynamics = MoodDynamics(mood_config("mood:stress", valence_tau=3, arousal_tau=4))
        state = dynamics.initialize(initialized_at=NOW, mood_id="mood:stress-state")
        for index in range(1, 101):
            target_valence = -1.0 if index % 2 else 1.0
            target_arousal = 1.0 if index % 2 else 0.0
            observation = make_affect(
                index, valence=target_valence, arousal=target_arousal
            )
            state = dynamics.update(
                state,
                observation,
                updated_at=NOW + timedelta(seconds=index * 2),
            ).state
            self.assertGreaterEqual(state.valence, -1.0)
            self.assertLessEqual(state.valence, 1.0)
            self.assertGreaterEqual(state.arousal, 0.0)
            self.assertLessEqual(state.arousal, 1.0)

    def test_motivational_tendency_ttl_is_enforced_at_exact_expiry(self):
        result = make_result(ttl=10)
        tendency = result.selected[0]
        inbox = ProposalInbox(
            ProposalInboxConfig(
                "inbox:evaluation", "1", ("policy:evaluation",), max_pending=4
            )
        )
        submitted_at = NOW + timedelta(seconds=3)
        receipt = inbox.submit(result, submitted_at=submitted_at)
        self.assertEqual(len(receipt.added_entry_ids), 1)
        expired = inbox.refresh_expired(at=tendency.expires_at)
        self.assertEqual(expired, (tendency.tendency_id,))
        self.assertEqual(inbox.list_pending(), ())
        self.assertEqual(
            inbox.get(tendency.tendency_id).status,
            ProposalReviewStatus.EXPIRED,
        )

    def test_acknowledgement_is_review_metadata_not_action_permission(self):
        result = make_result()
        tendency = result.selected[0]
        inbox = ProposalInbox(
            ProposalInboxConfig(
                "inbox:review-only", "1", ("policy:evaluation",), max_pending=4
            )
        )
        inbox.submit(result, submitted_at=NOW + timedelta(seconds=3))
        reviewed = inbox.review(
            tendency.tendency_id,
            status=ProposalReviewStatus.ACKNOWLEDGED,
            reviewer_id="reviewer:evaluation",
            reviewed_at=NOW + timedelta(seconds=4),
        )
        self.assertEqual(reviewed.status, ProposalReviewStatus.ACKNOWLEDGED)
        self.assertFalse(hasattr(reviewed, "execute"))
        self.assertFalse(hasattr(reviewed, "approved_action"))


if __name__ == "__main__":
    unittest.main()
