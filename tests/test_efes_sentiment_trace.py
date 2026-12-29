from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    ContradictionMode, EvidenceStatus, NonPersonalTargetRegistry,
    SentimentDirection, SentimentEngine, SentimentEvaluationPolicy,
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
