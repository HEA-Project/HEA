"""Synthetic tests for non-executable EFES motivational tendencies."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    AffectiveEvent,
    AppraisalCondition,
    AppraisalDimension,
    ConditionOperator,
    EmotionEpisode,
    EvidenceStatus,
    EventProvenance,
    MotivationError,
    MotivationalEngine,
    NumericScale,
    TendencyKind,
    TendencyRule,
    build_payload_appraisal_engine,
    create_emotion_episode,
    transition_episode,
    EpisodeState,
)


NOW = datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc)


def make_profile(appraisal=None, *, event_id="event:motivation", event_type="appraisal.observation"):
    event = AffectiveEvent(
        event_id=event_id,
        event_type=event_type,
        source="fixture.motivation",
        occurred_at=NOW,
        received_at=NOW,
        payload={"appraisal": dict(appraisal or {})},
        provenance=EventProvenance(
            "fixture.motivation",
            "synthetic",
            ("fixture:motivation-source",),
        ),
    )
    return build_payload_appraisal_engine().evaluate(event, evaluated_at=NOW).profile


def make_episode(profile, *, episode_id="episode:motivation"):
    from hea.efes import AppraisalRunResult
    result = AppraisalRunResult(
        profile=profile,
        diagnostics=(),
        schema_id="efes.appraisal.default",
        schema_version=1,
    )
    return create_emotion_episode(result, episode_id=episode_id, created_at=NOW)


def rule(
    rule_id="rule:explore",
    *,
    kind=TendencyKind.EXPLORE,
    conditions=None,
    priority=0.7,
    urgency=0.4,
    ttl=60.0,
    enabled=True,
):
    return TendencyRule(
        rule_id=rule_id,
        version="1",
        kind=kind,
        conditions=tuple(
            (
                AppraisalCondition(
                    "novelty", ConditionOperator.GREATER_THAN_OR_EQUAL, 0.5
                ),
            ) if conditions is None else conditions
        ),
        priority=priority,
        urgency=urgency,
        ttl_seconds=ttl,
        enabled=enabled,
    )


class AppraisalConditionTests(unittest.TestCase):
    def test_gte_condition_round_trip(self):
        item = AppraisalCondition("novelty", ConditionOperator.GREATER_THAN_OR_EQUAL, 0.5)
        self.assertEqual(AppraisalCondition.from_dict(item.to_dict()), item)

    def test_lte_condition_supported(self):
        item = AppraisalCondition("goal_relevance", ConditionOperator.LESS_THAN_OR_EQUAL, 0.25)
        self.assertEqual(item.operator, ConditionOperator.LESS_THAN_OR_EQUAL)

    def test_between_requires_upper_threshold(self):
        with self.assertRaises(MotivationError):
            AppraisalCondition("novelty", ConditionOperator.BETWEEN, 0.2)

    def test_between_bounds_are_ordered(self):
        with self.assertRaises(MotivationError):
            AppraisalCondition(
                "novelty", ConditionOperator.BETWEEN, 0.8, upper_threshold=0.2
            )

    def test_upper_threshold_not_allowed_for_gte(self):
        with self.assertRaises(MotivationError):
            AppraisalCondition(
                "novelty", ConditionOperator.GREATER_THAN_OR_EQUAL, 0.2,
                upper_threshold=0.7,
            )

    def test_rejects_nonfinite_and_boolean_thresholds(self):
        for value in (True, float("nan"), float("inf"), 10 ** 1000):
            with self.subTest(value=str(value)[:20]):
                with self.assertRaises(MotivationError):
                    AppraisalCondition("novelty", ConditionOperator.GREATER_THAN_OR_EQUAL, value)

    def test_rejects_unsafe_dimension_names(self):
        with self.assertRaises(MotivationError):
            AppraisalCondition("raw user text", ConditionOperator.GREATER_THAN_OR_EQUAL, 0.5)


class TendencyRuleTests(unittest.TestCase):
    def test_rule_round_trip(self):
        original = rule()
        self.assertEqual(TendencyRule.from_dict(original.to_dict()), original)

    def test_rule_requires_condition(self):
        with self.assertRaises(MotivationError):
            rule(conditions=())

    def test_duplicate_dimensions_rejected(self):
        with self.assertRaises(MotivationError):
            rule(conditions=(
                AppraisalCondition("novelty", ConditionOperator.GREATER_THAN_OR_EQUAL, 0.2),
                AppraisalCondition("novelty", ConditionOperator.LESS_THAN_OR_EQUAL, 0.9),
            ))

    def test_priority_and_urgency_are_bounded(self):
        for kwargs in ({"priority": -0.1}, {"priority": 1.1}, {"urgency": 1.5}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(MotivationError):
                    rule(**kwargs)

    def test_ttl_is_bounded(self):
        for value in (0.0, -1.0, 86_401.0):
            with self.subTest(ttl=value):
                with self.assertRaises(MotivationError):
                    rule(ttl=value)

    def test_enabled_must_be_bool(self):
        with self.assertRaises(MotivationError):
            rule(enabled=1)

    def test_rule_rejects_extra_serialized_fields(self):
        data = rule().to_dict()
        data["command"] = "execute"
        with self.assertRaises(MotivationError):
            TendencyRule.from_dict(data)


class MotivationalEngineTests(unittest.TestCase):
    def setUp(self):
        self.profile = make_profile({
            "novelty": 0.8,
            "goal_relevance": 0.75,
            "goal_congruence": -0.2,
        })
        self.episode = make_episode(self.profile)

    def test_matching_rule_emits_internal_tendency(self):
        engine = MotivationalEngine((rule(),))
        result = engine.evaluate(self.profile, self.episode, evaluated_at=NOW + timedelta(seconds=1))
        self.assertEqual(len(result.proposals), 1)
        proposal = result.proposals[0]
        self.assertEqual(proposal.kind, TendencyKind.EXPLORE)
        self.assertEqual(proposal.rule_id, "rule:explore")
        self.assertEqual(proposal.event_id, self.profile.event_id)
        self.assertEqual(proposal.episode_id, self.episode.episode_id)

    def test_nonmatching_rule_emits_no_proposal(self):
        engine = MotivationalEngine((rule(
            conditions=(AppraisalCondition(
                "novelty", ConditionOperator.GREATER_THAN_OR_EQUAL, 0.95
            ),)
        ),))
        result = engine.evaluate(self.profile, self.episode, evaluated_at=NOW + timedelta(seconds=1))
        self.assertEqual(result.proposals, ())
        self.assertEqual(result.diagnostics, ())

    def test_multiple_tendencies_can_coexist_and_are_sorted(self):
        rules = (
            rule("rule:low", kind=TendencyKind.WAIT, priority=0.2, urgency=0.4),
            rule("rule:high", kind=TendencyKind.EXPLORE, priority=0.9, urgency=0.5),
            rule("rule:middle", kind=TendencyKind.REVIEW, priority=0.6, urgency=0.8),
        )
        result = MotivationalEngine(rules).evaluate(
            self.profile, self.episode, evaluated_at=NOW + timedelta(seconds=1)
        )
        self.assertEqual(len(result.proposals), 3)
        self.assertEqual(
            [item.kind for item in result.proposals],
            [TendencyKind.EXPLORE, TendencyKind.REVIEW, TendencyKind.WAIT],
        )

    def test_equal_priority_uses_urgency_as_secondary_sort(self):
        rules = (
            rule("rule:slow", kind=TendencyKind.WAIT, priority=0.5, urgency=0.1),
            rule("rule:urgent", kind=TendencyKind.ATTEND, priority=0.5, urgency=0.9),
        )
        result = MotivationalEngine(rules).evaluate(
            self.profile, self.episode, evaluated_at=NOW + timedelta(seconds=1)
        )
        self.assertEqual(result.proposals[0].kind, TendencyKind.ATTEND)

    def test_disabled_rule_is_not_evaluated(self):
        result = MotivationalEngine((rule(enabled=False),)).evaluate(
            self.profile, self.episode, evaluated_at=NOW + timedelta(seconds=1)
        )
        self.assertEqual(result.proposals, ())
        self.assertEqual(result.diagnostics, ())

    def test_unknown_dimension_emits_diagnostic_no_proposal(self):
        profile = make_profile({"goal_relevance": 0.4})
        episode = make_episode(profile)
        result = MotivationalEngine((rule(),)).evaluate(
            profile, episode, evaluated_at=NOW + timedelta(seconds=1)
        )
        self.assertEqual(result.proposals, ())
        self.assertIn("dimension_unknown", {item.code for item in result.diagnostics})

    def test_missing_dimension_emits_diagnostic_no_proposal(self):
        profile = make_profile({"goal_relevance": 0.5})
        episode = make_episode(profile)
        missing_rule = rule(conditions=(AppraisalCondition(
            "novelty", ConditionOperator.GREATER_THAN_OR_EQUAL, 0.2
        ),))
        result = MotivationalEngine((missing_rule,)).evaluate(
            profile, episode, evaluated_at=NOW + timedelta(seconds=1)
        )
        self.assertIn("dimension_unknown", {item.code for item in result.diagnostics})

    def test_threshold_out_of_dimension_scale_is_rejected_at_evaluation(self):
        profile = make_profile({"novelty": 0.8})
        episode = make_episode(profile)
        invalid_threshold = rule(conditions=(AppraisalCondition(
            "novelty", ConditionOperator.GREATER_THAN_OR_EQUAL, 2.0
        ),))
        result = MotivationalEngine((invalid_threshold,)).evaluate(
            profile, episode, evaluated_at=NOW + timedelta(seconds=1)
        )
        self.assertEqual(result.proposals, ())
        self.assertIn("threshold_out_of_scale", {item.code for item in result.diagnostics})

    def test_between_condition_is_evaluated(self):
        bounded = rule(conditions=(AppraisalCondition(
            "novelty", ConditionOperator.BETWEEN, 0.5, upper_threshold=0.9
        ),))
        result = MotivationalEngine((bounded,)).evaluate(
            self.profile, self.episode, evaluated_at=NOW + timedelta(seconds=1)
        )
        self.assertEqual(len(result.proposals), 1)

    def test_inferred_status_propagates_to_tendency(self):
        dimensions = dict(self.profile.dimensions)
        dimensions["novelty"] = AppraisalDimension(
            name="novelty",
            value=0.8,
            status=EvidenceStatus.INFERRED,
            confidence=0.6,
            provenance=("evaluator:inferred",),
            scale=NumericScale(0.0, 1.0),
        )
        inferred_profile = replace(self.profile, dimensions=dimensions)
        episode = make_episode(inferred_profile, episode_id="episode:inferred")
        result = MotivationalEngine((rule(),)).evaluate(
            inferred_profile, episode, evaluated_at=NOW + timedelta(seconds=1)
        )
        self.assertEqual(result.proposals[0].evidence_status, EvidenceStatus.INFERRED)

    def test_episode_must_be_active(self):
        resolved = transition_episode(
            self.episode,
            EpisodeState.RESOLVED,
            changed_at=NOW + timedelta(seconds=1),
            reason_code="event:done",
        )
        result = MotivationalEngine((rule(),)).evaluate(
            self.profile, resolved, evaluated_at=NOW + timedelta(seconds=2)
        )
        self.assertEqual(result.proposals, ())
        self.assertIn("episode_not_active", {item.code for item in result.diagnostics})

    def test_profile_episode_lineage_must_match(self):
        other_profile = make_profile(
            {"novelty": 0.8}, event_id="event:other"
        )
        with self.assertRaises(MotivationError):
            MotivationalEngine((rule(),)).evaluate(
                other_profile, self.episode, evaluated_at=NOW + timedelta(seconds=1)
            )

    def test_evaluation_timestamp_cannot_predate_profile(self):
        with self.assertRaises(MotivationError):
            MotivationalEngine((rule(),)).evaluate(
                self.profile, self.episode, evaluated_at=NOW - timedelta(seconds=1)
            )

    def test_tendency_id_is_deterministic_for_same_inputs(self):
        engine = MotivationalEngine((rule(),))
        a = engine.evaluate(self.profile, self.episode, evaluated_at=NOW + timedelta(seconds=1))
        b = engine.evaluate(self.profile, self.episode, evaluated_at=NOW + timedelta(seconds=1))
        self.assertEqual(a.proposals[0].tendency_id, b.proposals[0].tendency_id)

    def test_tendency_expires_after_declared_ttl(self):
        result = MotivationalEngine((rule(ttl=5.0),)).evaluate(
            self.profile, self.episode, evaluated_at=NOW + timedelta(seconds=1)
        )
        tendency = result.proposals[0]
        self.assertTrue(tendency.is_valid_at(NOW + timedelta(seconds=2)))
        self.assertFalse(tendency.is_valid_at(NOW + timedelta(seconds=6)))

    def test_tendency_round_trip(self):
        result = MotivationalEngine((rule(),)).evaluate(
            self.profile, self.episode, evaluated_at=NOW + timedelta(seconds=1)
        )
        tendency = result.proposals[0]
        self.assertEqual(type(tendency).from_dict(tendency.to_dict()), tendency)

    def test_run_result_rejects_mismatched_proposal_lineage(self):
        from hea.efes import MotivationRunResult
        result = MotivationalEngine((rule(),)).evaluate(
            self.profile, self.episode, evaluated_at=NOW + timedelta(seconds=1)
        )
        with self.assertRaises(MotivationError):
            MotivationRunResult(
                episode_id="episode:other",
                event_id=result.event_id,
                appraisal_profile_id=result.appraisal_profile_id,
                evaluated_at=result.evaluated_at,
                proposals=result.proposals,
                diagnostics=result.diagnostics,
            )

    def test_output_has_no_execution_capability_or_command_field(self):
        tendency = MotivationalEngine((rule(),)).evaluate(
            self.profile, self.episode, evaluated_at=NOW + timedelta(seconds=1)
        ).proposals[0]
        self.assertFalse(hasattr(tendency, "execute"))
        self.assertFalse(hasattr(tendency, "command"))
        self.assertFalse(hasattr(tendency, "tool_name"))

    def test_duplicate_rule_ids_rejected(self):
        with self.assertRaises(MotivationError):
            MotivationalEngine((rule("same"), rule("same", kind=TendencyKind.REVIEW)))

    def test_rule_count_is_bounded(self):
        too_many = tuple(rule(f"rule:{i}") for i in range(129))
        with self.assertRaises(MotivationError):
            MotivationalEngine(too_many)

    def test_proposal_count_limit_is_enforced(self):
        rules = (
            rule("rule:a"),
            rule("rule:b", kind=TendencyKind.REVIEW),
        )
        with self.assertRaises(MotivationError):
            MotivationalEngine(rules, max_proposals=1).evaluate(
                self.profile, self.episode, evaluated_at=NOW + timedelta(seconds=1)
            )

    def test_no_active_rules_can_return_empty_result(self):
        result = MotivationalEngine(()).evaluate(
            self.profile, self.episode, evaluated_at=NOW + timedelta(seconds=1)
        )
        self.assertEqual(result.proposals, ())


if __name__ == "__main__":
    unittest.main()
