from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    ContradictionMode, EvidenceStatus, NonPersonalTargetRegistry,
    SentimentDirection, SentimentEngine, SentimentEvaluationPolicy,
    SentimentExclusionReason,
    SentimentEvidence, SentimentStance, SentimentTargetKind,
)


NOW = datetime(2026, 12, 28, 18, 0, tzinfo=timezone.utc)


def fixture():
    registry = NonPersonalTargetRegistry()
    target = registry.register(
        "project:hea", SentimentTargetKind.PROJECT,
        registered_by="test.registry", registered_at=NOW,
    )
    policy = SentimentEvaluationPolicy(
        policy_id="policy:trace", version="1.0.0",
        evidence_window_seconds=600, validity_seconds=3600,
        allowed_statuses=(EvidenceStatus.OBSERVED, EvidenceStatus.DERIVED),
        minimum_evidence_count=1, maximum_evidence_count=8,
        contradiction_mode=ContradictionMode.PRESERVE_AMBIVALENCE,
        dominance_threshold=0.25, emit_valence=True, emit_importance=True,
    )
    return registry, target, policy


def evidence(evidence_id, direction, strength, *, age=60, status=EvidenceStatus.OBSERVED):
    return SentimentEvidence(
        evidence_id=evidence_id, target_ref="project:hea",
        event_ref=f"event:{evidence_id}", direction=direction, strength=strength,
        status=status, observed_at=NOW - timedelta(seconds=age),
        provenance=(f"event:{evidence_id}", "source:fixture"), importance=0.5,
    )


class SentimentTraceTests(unittest.TestCase):
    def test_trace_explains_positive_and_negative_contributions(self):
        registry, target, policy = fixture()
        batch = (
            evidence("evidence:positive", SentimentDirection.SUPPORTS, 0.7),
            evidence("evidence:negative", SentimentDirection.OPPOSES, 0.2),
            evidence("evidence:stale", SentimentDirection.SUPPORTS, 0.9, age=900),
        )
        result = SentimentEngine(registry).evaluate_with_trace(
            target, batch, policy, evaluated_at=NOW,
        )
        self.assertIs(result.update.disposition.stance, SentimentStance.AMBIVALENT)
        self.assertEqual(len(result.trace.contributions), 2)
        self.assertEqual(result.trace.excluded_evidence_ids, ("evidence:stale",))
        self.assertAlmostEqual(result.trace.positive_strength, 0.7)
        self.assertAlmostEqual(result.trace.negative_strength, 0.2)
        self.assertAlmostEqual(result.trace.normalized_balance, 0.5 / 0.9)
        self.assertEqual(result.trace.disposition_id, result.update.disposition.disposition_id)

    def test_trace_reports_specific_policy_exclusion_reasons(self):
        registry, target, policy = fixture()
        batch = (
            evidence("evidence:stale", SentimentDirection.SUPPORTS, 0.9, age=900),
            evidence("evidence:inferred", SentimentDirection.OPPOSES, 0.4, status=EvidenceStatus.INFERRED),
            evidence("evidence:valid", SentimentDirection.SUPPORTS, 0.7),
        )
        result = SentimentEngine(registry).evaluate_with_trace(
            target, batch, policy, evaluated_at=NOW,
        )
        reasons = {item.evidence_id: item.reason for item in result.trace.exclusions}
        self.assertEqual(reasons["evidence:stale"], SentimentExclusionReason.OUTSIDE_EVIDENCE_WINDOW)
        self.assertEqual(reasons["evidence:inferred"], SentimentExclusionReason.STATUS_NOT_ALLOWED)
        self.assertEqual(result.trace.excluded_evidence_ids, ("evidence:inferred", "evidence:stale"))
        exported = result.trace.to_dict()["exclusions"]
        self.assertEqual(
            {item["reason"] for item in exported},
            {"outside_evidence_window", "status_not_allowed"},
        )

    def test_exclusion_trace_order_is_independent_of_input_batch_order(self):
        registry, target, policy = fixture()
        stale = evidence("evidence:stale", SentimentDirection.SUPPORTS, 0.9, age=900)
        inferred = evidence("evidence:inferred", SentimentDirection.OPPOSES, 0.4, status=EvidenceStatus.INFERRED)
        valid = evidence("evidence:valid", SentimentDirection.SUPPORTS, 0.7)
        engine = SentimentEngine(registry)
        forward = engine.evaluate_with_trace(target, (stale, inferred, valid), policy, evaluated_at=NOW)
        reverse = engine.evaluate_with_trace(target, (valid, inferred, stale), policy, evaluated_at=NOW)
        self.assertEqual(
            forward.trace.excluded_evidence_ids,
            reverse.trace.excluded_evidence_ids,
        )
        self.assertEqual(
            [item.reason_codes for item in forward.trace.exclusions],
            [item.reason_codes for item in reverse.trace.exclusions],
        )

    def test_trace_preserves_multiple_exclusion_reasons(self):
        registry, target, policy = fixture()
        batch = (
            evidence(
                "evidence:stale-inferred",
                SentimentDirection.SUPPORTS,
                0.8,
                age=900,
                status=EvidenceStatus.INFERRED,
            ),
            evidence("evidence:valid", SentimentDirection.OPPOSES, 0.3),
        )
        result = SentimentEngine(registry).evaluate_with_trace(
            target, batch, policy, evaluated_at=NOW,
        )
        excluded = result.trace.exclusions[0]
        self.assertEqual(
            set(item.value for item in excluded.reason_codes),
            {"outside_evidence_window", "status_not_allowed"},
        )

    def test_trace_does_not_change_normal_proposal(self):
        registry, target, policy = fixture()
        batch = (evidence("evidence:one", SentimentDirection.SUPPORTS, 0.6),)
        engine = SentimentEngine(registry)
        normal = engine.propose_update(target, batch, policy, evaluated_at=NOW)
        explained = engine.evaluate_with_trace(target, batch, policy, evaluated_at=NOW)
        self.assertEqual(normal.disposition.to_dict(), explained.update.disposition.to_dict())
        self.assertEqual(normal.evidence_ids, explained.update.evidence_ids)

    def test_trace_contains_metadata_not_raw_content(self):
        registry, target, policy = fixture()
        result = SentimentEngine(registry).evaluate_with_trace(
            target, (evidence("evidence:one", SentimentDirection.SUPPORTS, 0.5),),
            policy, evaluated_at=NOW,
        )
        payload = result.trace.to_dict()
        self.assertNotIn("text", payload)
        self.assertNotIn("content", payload)
        self.assertEqual(payload["stance"], SentimentStance.POSITIVE.value)

    def test_insufficient_evidence_remains_unknown_and_unresolved(self):
        registry, target, policy = fixture()
        strict = SentimentEvaluationPolicy(
            policy_id="policy:trace-strict", version="1.0.0",
            evidence_window_seconds=600, validity_seconds=3600,
            allowed_statuses=(EvidenceStatus.OBSERVED,),
            minimum_evidence_count=2, maximum_evidence_count=8,
            contradiction_mode=ContradictionMode.PRESERVE_AMBIVALENCE,
            dominance_threshold=0.25, emit_valence=True, emit_importance=True,
        )
        result = SentimentEngine(registry).evaluate_with_trace(
            target,
            (evidence("evidence:one", SentimentDirection.SUPPORTS, 0.8),),
            strict, evaluated_at=NOW,
        )
        self.assertIs(result.trace.stance, SentimentStance.UNRESOLVED)
        self.assertIs(result.trace.evidence_status, EvidenceStatus.UNKNOWN)
        self.assertEqual(result.trace.contributions[0].evidence_id, "evidence:one")


if __name__ == "__main__":
    unittest.main()
