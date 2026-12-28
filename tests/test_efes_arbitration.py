"""Synthetic tests for deterministic, non-executable tendency arbitration."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    AppraisalCondition,
    AffectiveEvent,
    ArbitrationError,
    ArbitrationPolicy,
    ConditionOperator,
    EventProvenance,
    MotivationRunResult,
    MotivationalEngine,
    SuppressionReason,
    TendencyArbitrator,
    TendencyConflictRule,
    TendencyKind,
    TendencyRule,
    build_payload_appraisal_engine,
    create_emotion_episode,
)


NOW = datetime(2026, 12, 27, 19, 0, tzinfo=timezone.utc)


def make_run(rules, *, event_id="event:arbitration", evaluated_at=None, ttl=120.0):
    event = AffectiveEvent(
        event_id=event_id,
        event_type="appraisal.observation",
        source="fixture.arbitration",
        occurred_at=NOW,
        received_at=NOW,
        payload={"appraisal": {"novelty": 0.9}},
        provenance=EventProvenance(
            "fixture.arbitration", "synthetic", ("fixture:arb-source",)
        ),
    )
    appraisal_result = build_payload_appraisal_engine().evaluate(event, evaluated_at=NOW)
    profile = appraisal_result.profile
    episode = create_emotion_episode(
        appraisal_result,
        episode_id=f"episode:{event_id.split(':')[-1]}",
    )
    timestamp = evaluated_at or NOW + timedelta(seconds=1)
    return MotivationalEngine(tuple(rules)).evaluate(profile, episode, evaluated_at=timestamp)


def make_rule(rule_id, kind, *, priority, urgency=0.5, ttl=120.0):
    return TendencyRule(
        rule_id=rule_id,
        version="1",
        kind=kind,
        conditions=(
            AppraisalCondition(
                "novelty", ConditionOperator.GREATER_THAN_OR_EQUAL, 0.5
            ),
        ),
        priority=priority,
        urgency=urgency,
        ttl_seconds=ttl,
    )


class ConflictRuleTests(unittest.TestCase):
    def test_conflict_rule_round_trip(self):
        rule = TendencyConflictRule(
            "conflict:explore-wait",
            TendencyKind.EXPLORE,
            TendencyKind.WAIT,
            TendencyKind.WAIT,
        )
        self.assertEqual(TendencyConflictRule.from_dict(rule.to_dict()), rule)

    def test_conflict_rule_requires_distinct_kinds(self):
        with self.assertRaises(ArbitrationError):
            TendencyConflictRule(
                "conflict:self",
                TendencyKind.EXPLORE,
                TendencyKind.EXPLORE,
            )

    def test_preferred_kind_must_be_an_endpoint(self):
        with self.assertRaises(ArbitrationError):
            TendencyConflictRule(
                "conflict:bad-pref",
                TendencyKind.EXPLORE,
                TendencyKind.WAIT,
                TendencyKind.REVIEW,
            )

    def test_policy_round_trip(self):
        policy = ArbitrationPolicy(
            "policy:test",
            "1",
            (
                TendencyConflictRule(
                    "conflict:one",
                    TendencyKind.EXPLORE,
                    TendencyKind.WAIT,
                    TendencyKind.WAIT,
                ),
            ),
            max_selected=8,
        )
        self.assertEqual(ArbitrationPolicy.from_dict(policy.to_dict()), policy)

    def test_duplicate_conflict_pairs_rejected_regardless_of_order(self):
        with self.assertRaises(ArbitrationError):
            ArbitrationPolicy(
                "policy:duplicate",
                "1",
                (
                    TendencyConflictRule("conflict:a", TendencyKind.EXPLORE, TendencyKind.WAIT),
                    TendencyConflictRule("conflict:b", TendencyKind.WAIT, TendencyKind.EXPLORE),
                ),
            )

    def test_max_selected_is_bounded(self):
        for value in (0, 65, True):
            with self.subTest(value=value):
                with self.assertRaises(ArbitrationError):
                    ArbitrationPolicy("policy:limit", "1", (), max_selected=value)


class TendencyArbitratorTests(unittest.TestCase):
    def test_no_conflicts_preserves_coexisting_proposals(self):
        run = make_run((
            make_rule("rule:explore", TendencyKind.EXPLORE, priority=0.8),
            make_rule("rule:review", TendencyKind.REVIEW, priority=0.6),
        ))
        result = TendencyArbitrator(
            ArbitrationPolicy("policy:none", "1", ())
        ).arbitrate(run, evaluated_at=NOW + timedelta(seconds=2))
        self.assertEqual(len(result.selected), 2)
        self.assertEqual(result.suppressed, ())

    def test_priority_resolves_conflict_when_no_preference_declared(self):
        run = make_run((
            make_rule("rule:explore", TendencyKind.EXPLORE, priority=0.9),
            make_rule("rule:wait", TendencyKind.WAIT, priority=0.4),
        ))
        policy = ArbitrationPolicy(
            "policy:priority",
            "1",
            (
                TendencyConflictRule(
                    "conflict:explore-wait",
                    TendencyKind.EXPLORE,
                    TendencyKind.WAIT,
                ),
            ),
        )
        result = TendencyArbitrator(policy).arbitrate(
            run, evaluated_at=NOW + timedelta(seconds=2)
        )
        self.assertEqual(len(result.selected), 1)
        self.assertEqual(result.selected[0].kind, TendencyKind.EXPLORE)
        self.assertEqual(result.suppressed[0].reason, SuppressionReason.PRIORITY)

    def test_explicit_preferred_kind_overrides_higher_priority(self):
        run = make_run((
            make_rule("rule:explore", TendencyKind.EXPLORE, priority=0.95),
            make_rule("rule:wait", TendencyKind.WAIT, priority=0.2),
        ))
        policy = ArbitrationPolicy(
            "policy:prefer-wait",
            "1",
            (
                TendencyConflictRule(
                    "conflict:explore-wait",
                    TendencyKind.EXPLORE,
                    TendencyKind.WAIT,
                    TendencyKind.WAIT,
                ),
            ),
        )
        result = TendencyArbitrator(policy).arbitrate(
            run, evaluated_at=NOW + timedelta(seconds=2)
        )
        self.assertEqual(len(result.selected), 1)
        self.assertEqual(result.selected[0].kind, TendencyKind.WAIT)
        self.assertEqual(result.suppressed[0].reason, SuppressionReason.PREFERRED_KIND)

    def test_existing_preferred_kind_blocks_nonpreferred_candidate(self):
        run = make_run((
            make_rule("rule:wait", TendencyKind.WAIT, priority=0.9),
            make_rule("rule:explore", TendencyKind.EXPLORE, priority=0.2),
        ))
        policy = ArbitrationPolicy(
            "policy:prefer-wait",
            "1",
            (
                TendencyConflictRule(
                    "conflict:explore-wait",
                    TendencyKind.EXPLORE,
                    TendencyKind.WAIT,
                    TendencyKind.WAIT,
                ),
            ),
        )
        result = TendencyArbitrator(policy).arbitrate(
            run, evaluated_at=NOW + timedelta(seconds=2)
        )
        self.assertEqual(result.selected[0].kind, TendencyKind.WAIT)
        self.assertEqual(result.suppressed[0].reason, SuppressionReason.PREFERRED_KIND)

    def test_symmetric_conflict_is_applied_independent_of_endpoint_order(self):
        run = make_run((
            make_rule("rule:wait", TendencyKind.WAIT, priority=0.5),
            make_rule("rule:explore", TendencyKind.EXPLORE, priority=0.5),
        ))
        policy = ArbitrationPolicy(
            "policy:symmetric",
            "1",
            (
                TendencyConflictRule(
                    "conflict:symmetric",
                    TendencyKind.WAIT,
                    TendencyKind.EXPLORE,
                ),
            ),
        )
        result = TendencyArbitrator(policy).arbitrate(
            run, evaluated_at=NOW + timedelta(seconds=2)
        )
        self.assertEqual(len(result.selected), 1)
        self.assertEqual(len(result.suppressed), 1)

    def test_capacity_limit_suppresses_overflow_proposals(self):
        run = make_run((
            make_rule("rule:explore", TendencyKind.EXPLORE, priority=0.8),
            make_rule("rule:review", TendencyKind.REVIEW, priority=0.7),
        ))
        result = TendencyArbitrator(
            ArbitrationPolicy("policy:capacity", "1", (), max_selected=1)
        ).arbitrate(run, evaluated_at=NOW + timedelta(seconds=2))
        self.assertEqual(len(result.selected), 1)
        self.assertEqual(result.suppressed[0].reason, SuppressionReason.CAPACITY_LIMIT)
        self.assertIsNone(result.suppressed[0].winner_tendency_id)

    def test_expired_proposals_are_separated(self):
        run = make_run((
            make_rule("rule:short", TendencyKind.REVIEW, priority=0.7, ttl=2.0),
        ))
        result = TendencyArbitrator(
            ArbitrationPolicy("policy:expiry", "1", ())
        ).arbitrate(run, evaluated_at=NOW + timedelta(seconds=10))
        self.assertEqual(result.selected, ())
        self.assertEqual(len(result.expired_tendency_ids), 1)

    def test_arbitration_cannot_run_before_motivation_evaluation(self):
        run = make_run((make_rule("rule:wait", TendencyKind.WAIT, priority=0.5),))
        with self.assertRaises(ArbitrationError):
            TendencyArbitrator(
                ArbitrationPolicy("policy:time", "1", ())
            ).arbitrate(run, evaluated_at=NOW)

    def test_policy_lineage_is_recorded(self):
        run = make_run((make_rule("rule:wait", TendencyKind.WAIT, priority=0.5),))
        policy = ArbitrationPolicy("policy:lineage", "2", ())
        result = TendencyArbitrator(policy).arbitrate(
            run, evaluated_at=NOW + timedelta(seconds=2)
        )
        self.assertEqual(result.policy_id, "policy:lineage")
        self.assertEqual(result.policy_version, "2")
        self.assertEqual(result.episode_id, run.episode_id)

    def test_arbitration_result_rejects_duplicate_ids_across_categories(self):
        run = make_run((make_rule("rule:wait", TendencyKind.WAIT, priority=0.5),))
        selected = run.proposals[0]
        with self.assertRaises(ArbitrationError):
            from hea.efes import ArbitrationResult
            ArbitrationResult(
                policy_id="policy:bad",
                policy_version="1",
                episode_id=run.episode_id,
                event_id=run.event_id,
                appraisal_profile_id=run.appraisal_profile_id,
                evaluated_at=NOW + timedelta(seconds=2),
                selected=(selected,),
                suppressed=(),
                expired_tendency_ids=(selected.tendency_id,),
            )

    def test_arbitrator_returns_only_typed_data_and_no_executor(self):
        run = make_run((make_rule("rule:wait", TendencyKind.WAIT, priority=0.5),))
        result = TendencyArbitrator(
            ArbitrationPolicy("policy:noexec", "1", ())
        ).arbitrate(run, evaluated_at=NOW + timedelta(seconds=2))
        self.assertFalse(hasattr(result, "execute"))
        self.assertFalse(hasattr(result.selected[0], "execute"))

    def test_policy_empty_means_no_conflict_not_no_selection(self):
        run = make_run((
            make_rule("rule:wait", TendencyKind.WAIT, priority=0.5),
            make_rule("rule:review", TendencyKind.REVIEW, priority=0.4),
        ))
        result = TendencyArbitrator(ArbitrationPolicy("policy:empty", "1", ())).arbitrate(
            run, evaluated_at=NOW + timedelta(seconds=2)
        )
        self.assertEqual(len(result.selected), 2)


if __name__ == "__main__":
    unittest.main()
