"""I6 RegulationProposal and proposal-only RegulationEngine tests."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    EvidenceStatus, RegulationDimensionSnapshot, RegulationTargetSnapshot,
    RegulationRule, RegulationPolicy, RegulationOperation, RegulationComparator,
    RegulationProposal, RegulationRunResult, RegulationDiagnostic,
    RegulationEngine, RegulationError, RegulationInputError,
    RegulationPolicyError, RegulationCompatibilityError,
    RegulationCapacityError,
)

NOW = datetime(2026, 12, 28, 19, 0, tzinfo=timezone.utc)


def dimension(value=0.9, *, status=EvidenceStatus.OBSERVED, name="valence"):
    provenance = () if status is EvidenceStatus.UNKNOWN else ("event:reg",)
    return RegulationDimensionSnapshot(name, value, status, provenance)


def target(*, observed_at=NOW, value=0.9, status=EvidenceStatus.OBSERVED,
           module="core_affect", state_ref="affect:001", revision=4):
    return RegulationTargetSnapshot(
        module, state_ref, revision, observed_at,
        (dimension(value, status=status),), ("event:reg",),
    )


def rule(*, operation=RegulationOperation.BOUND,
         comparator=RegulationComparator.GREATER_THAN,
         threshold=0.8, parameters=None, statuses=None, rule_id="rule:bound",
         module="core_affect", enabled=True):
    return RegulationRule(
        rule_id=rule_id, target_module=module, dimension="valence",
        comparator=comparator, operation=operation,
        threshold=threshold if comparator in (RegulationComparator.LESS_THAN, RegulationComparator.GREATER_THAN) else None,
        upper_threshold=None,
        parameters=parameters if parameters is not None else (
            {"minimum": -0.5, "maximum": 0.5} if operation is RegulationOperation.BOUND else
            {"config_ref": "mood-config", "config_version": "1"} if operation is RegulationOperation.DECAY_TO_BASELINE else {}
        ),
        reason_code="policy.test",
        allowed_evidence_statuses=statuses or (EvidenceStatus.OBSERVED, EvidenceStatus.DERIVED),
        enabled=enabled,
    )


def policy(*rules, **overrides):
    values = {
        "policy_id": "regulation:test",
        "version": "1.0",
        "rules": tuple(rules),
        "proposal_ttl_seconds": 30,
        "max_target_age_seconds": 3600,
        "max_proposals": 16,
    }
    values.update(overrides)
    return RegulationPolicy(**values)


class RegulationContractTests(unittest.TestCase):
    def test_target_snapshot_round_trip(self):
        item = target()
        self.assertEqual(RegulationTargetSnapshot.from_dict(item.to_dict()), item)

    def test_unknown_dimension_requires_no_value_or_provenance(self):
        item = dimension(None, status=EvidenceStatus.UNKNOWN)
        self.assertIsNone(item.value)
        self.assertEqual(item.provenance, ())

    def test_unknown_dimension_rejects_fabricated_zero(self):
        with self.assertRaises(RegulationInputError):
            dimension(0.0, status=EvidenceStatus.UNKNOWN)

    def test_known_dimension_requires_provenance(self):
        with self.assertRaises(RegulationInputError):
            RegulationDimensionSnapshot("valence", 0.1, EvidenceStatus.OBSERVED, ())

    def test_target_rejects_duplicate_dimension_names(self):
        with self.assertRaises(RegulationInputError):
            RegulationTargetSnapshot(
                "mood", "mood:1", 1, NOW,
                (dimension(), dimension()), ("event:reg",),
            )

    def test_target_requires_positive_revision(self):
        with self.assertRaises(RegulationInputError):
            RegulationTargetSnapshot("mood", "mood:1", 0, NOW, (), ())

    def test_rule_and_policy_round_trip(self):
        configured = policy(rule(), rule(
            rule_id="rule:decay", operation=RegulationOperation.DECAY_TO_BASELINE,
            comparator=RegulationComparator.ALWAYS,
        ))
        restored = RegulationPolicy.from_dict(configured.to_dict())
        self.assertEqual(restored, configured)

    def test_bound_rule_requires_exact_interval_parameters(self):
        with self.assertRaises(RegulationPolicyError):
            rule(parameters={"minimum": 0.0, "maximum": 1.0, "callback": "run"})

    def test_bound_rule_rejects_inverted_interval(self):
        with self.assertRaises(RegulationPolicyError):
            rule(parameters={"minimum": 1.0, "maximum": 0.0})

    def test_decay_rule_requires_versioned_configuration(self):
        with self.assertRaises(RegulationPolicyError):
            rule(operation=RegulationOperation.DECAY_TO_BASELINE,
                 comparator=RegulationComparator.ALWAYS,
                 parameters={"config_ref": "config"})

    def test_unknown_comparator_only_allows_abstain(self):
        with self.assertRaises(RegulationPolicyError):
            rule(operation=RegulationOperation.HOLD, comparator=RegulationComparator.UNKNOWN,
                 statuses=(EvidenceStatus.UNKNOWN,))

    def test_unknown_evidence_cannot_be_allowed_for_mutating_operation(self):
        with self.assertRaises(RegulationPolicyError):
            rule(statuses=(EvidenceStatus.UNKNOWN,))

    def test_policy_rejects_duplicate_rule_ids(self):
        with self.assertRaises(RegulationPolicyError):
            policy(rule(), rule())

    def test_policy_rejects_excessive_proposal_count(self):
        with self.assertRaises(RegulationCapacityError):
            policy(rule(), max_proposals=9999)


class RegulationEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = RegulationEngine()

    def test_bound_match_emits_proposal_without_mutating_source(self):
        source = target()
        result = self.engine.evaluate((source,), policy(rule()), evaluated_at=NOW)
        self.assertEqual(len(result.proposals), 1)
        proposal = result.proposals[0]
        self.assertIs(RegulationOperation.BOUND, proposal.operation)
        self.assertEqual(proposal.expected_revision, 4)
        self.assertEqual(proposal.target_state_ref, "affect:001")
        self.assertEqual(proposal.parameters["minimum"], -0.5)
        self.assertEqual(source.dimensions[0].value, 0.9)
        self.assertFalse(hasattr(self.engine, "apply"))

    def test_bound_rule_not_matched_emits_no_proposal(self):
        result = self.engine.evaluate((target(value=0.2),), policy(rule()), evaluated_at=NOW)
        self.assertEqual(result.proposals, ())

    def test_decay_to_baseline_emits_config_reference_only(self):
        configured = rule(operation=RegulationOperation.DECAY_TO_BASELINE,
                          comparator=RegulationComparator.ALWAYS)
        result = self.engine.evaluate((target(),), policy(configured), evaluated_at=NOW)
        self.assertEqual(result.proposals[0].parameters["config_ref"], "mood-config")
        self.assertEqual(result.proposals[0].parameters["config_version"], "1")

    def test_hold_emits_proposal_without_parameters(self):
        configured = rule(operation=RegulationOperation.HOLD,
                          comparator=RegulationComparator.ALWAYS)
        result = self.engine.evaluate((target(),), policy(configured), evaluated_at=NOW)
        self.assertIs(RegulationOperation.HOLD, result.proposals[0].operation)
        self.assertEqual(dict(result.proposals[0].parameters), {})

    def test_abstain_is_emitted_when_evidence_is_unknown(self):
        result = self.engine.evaluate(
            (target(value=None, status=EvidenceStatus.UNKNOWN),),
            policy(rule()), evaluated_at=NOW,
        )
        proposal = result.proposals[0]
        self.assertIs(RegulationOperation.ABSTAIN, proposal.operation)
        self.assertIs(EvidenceStatus.UNKNOWN, proposal.evidence_status)
        self.assertEqual(proposal.reason_code, "evidence.not_permitted")

    def test_unknown_comparator_emits_only_abstain(self):
        configured = rule(
            operation=RegulationOperation.ABSTAIN,
            comparator=RegulationComparator.UNKNOWN,
            statuses=(EvidenceStatus.UNKNOWN,),
        )
        result = self.engine.evaluate(
            (target(value=None, status=EvidenceStatus.UNKNOWN),),
            policy(configured), evaluated_at=NOW,
        )
        self.assertIs(RegulationOperation.ABSTAIN, result.proposals[0].operation)
        self.assertIs(EvidenceStatus.UNKNOWN, result.proposals[0].evidence_status)

    def test_unknown_evidence_can_only_emit_hold_or_abstain(self):
        configured = rule(
            operation=RegulationOperation.HOLD,
            comparator=RegulationComparator.ALWAYS,
            statuses=(EvidenceStatus.UNKNOWN,),
        )
        result = self.engine.evaluate(
            (target(value=None, status=EvidenceStatus.UNKNOWN),),
            policy(configured), evaluated_at=NOW,
        )
        proposal = result.proposals[0]
        self.assertIs(RegulationOperation.HOLD, proposal.operation)
        self.assertIs(EvidenceStatus.UNKNOWN, proposal.evidence_status)
        self.assertEqual(proposal.provenance, ())

    def test_inferred_evidence_is_not_promoted_or_used_to_change_state(self):
        result = self.engine.evaluate(
            (target(status=EvidenceStatus.INFERRED),), policy(rule()), evaluated_at=NOW,
        )
        proposal = result.proposals[0]
        self.assertIs(RegulationOperation.ABSTAIN, proposal.operation)
        self.assertIs(EvidenceStatus.INFERRED, proposal.evidence_status)

    def test_request_reassessment_requires_new_event_and_budget(self):
        configured = rule(
            operation=RegulationOperation.REQUEST_REASSESSMENT,
            comparator=RegulationComparator.ALWAYS,
            parameters={}, rule_id="rule:reassess",
        )
        result = self.engine.evaluate(
            (target(),), policy(configured), evaluated_at=NOW,
            new_evidence_refs=("event:new", "event:already"),
            previously_processed_event_refs=("event:already",),
            reassessment_budget=2,
        )
        proposal = result.proposals[0]
        self.assertIs(RegulationOperation.REQUEST_REASSESSMENT, proposal.operation)
        self.assertEqual(proposal.parameters["event_refs"], ("event:new",))
        self.assertEqual(proposal.parameters["remaining_budget"], 1)
        self.assertIn("event:new", proposal.provenance)

    def test_reassessment_without_new_evidence_is_suppressed(self):
        configured = rule(
            operation=RegulationOperation.REQUEST_REASSESSMENT,
            comparator=RegulationComparator.ALWAYS,
            parameters={}, rule_id="rule:reassess",
        )
        result = self.engine.evaluate(
            (target(),), policy(configured), evaluated_at=NOW,
            new_evidence_refs=("event:old",),
            previously_processed_event_refs=("event:old",),
            reassessment_budget=1,
        )
        self.assertEqual(result.proposals, ())
        self.assertEqual(result.diagnostics[0].code, "reassessment.no_new_evidence")

    def test_reassessment_without_budget_is_suppressed(self):
        configured = rule(
            operation=RegulationOperation.REQUEST_REASSESSMENT,
            comparator=RegulationComparator.ALWAYS,
            parameters={}, rule_id="rule:reassess",
        )
        result = self.engine.evaluate(
            (target(),), policy(configured), evaluated_at=NOW,
            new_evidence_refs=("event:new",), reassessment_budget=0,
        )
        self.assertEqual(result.proposals, ())
        self.assertEqual(result.diagnostics[0].code, "reassessment.budget_exhausted")

    def test_only_one_reassessment_is_emitted_per_run(self):
        first = rule(operation=RegulationOperation.REQUEST_REASSESSMENT,
                     comparator=RegulationComparator.ALWAYS, parameters={}, rule_id="rule:a")
        second = rule(operation=RegulationOperation.REQUEST_REASSESSMENT,
                      comparator=RegulationComparator.ALWAYS, parameters={}, rule_id="rule:b")
        result = self.engine.evaluate(
            (target(),), policy(first, second), evaluated_at=NOW,
            new_evidence_refs=("event:new",), reassessment_budget=2,
        )
        self.assertEqual(len(result.proposals), 1)
        self.assertEqual(len(result.diagnostics), 1)
        self.assertEqual(result.diagnostics[0].code, "reassessment.already_requested")

    def test_stale_target_is_not_regulated(self):
        result = self.engine.evaluate(
            (target(observed_at=NOW - timedelta(days=2)),),
            policy(rule()), evaluated_at=NOW,
        )
        self.assertEqual(result.proposals, ())
        self.assertEqual(result.diagnostics[0].code, "target_stale")

    def test_future_target_is_rejected(self):
        with self.assertRaises(RegulationInputError):
            self.engine.evaluate(
                (target(observed_at=NOW + timedelta(seconds=1)),),
                policy(rule()), evaluated_at=NOW,
            )

    def test_missing_dimension_is_reported(self):
        missing = RegulationTargetSnapshot("core_affect", "affect:empty", 1, NOW, (), ())
        result = self.engine.evaluate((missing,), policy(rule()), evaluated_at=NOW)
        self.assertEqual(result.proposals, ())
        self.assertEqual(result.diagnostics[0].code, "dimension_missing")

    def test_target_module_is_matched_explicitly(self):
        result = self.engine.evaluate(
            (target(module="mood"),), policy(rule(module="core_affect")), evaluated_at=NOW,
        )
        self.assertEqual(result.proposals, ())

    def test_disabled_rule_is_ignored(self):
        result = self.engine.evaluate(
            (target(),), policy(rule(enabled=False)), evaluated_at=NOW,
        )
        self.assertEqual(result.proposals, ())

    def test_duplicate_target_snapshots_are_rejected(self):
        with self.assertRaises(RegulationInputError):
            self.engine.evaluate((target(), target()), policy(rule()), evaluated_at=NOW)

    def test_proposals_are_deterministic(self):
        configured = rule()
        a = self.engine.evaluate((target(),), policy(configured), evaluated_at=NOW)
        b = self.engine.evaluate((target(),), policy(configured), evaluated_at=NOW)
        self.assertEqual(a, b)
        self.assertEqual(a.proposals[0].proposal_id, b.proposals[0].proposal_id)

    def test_target_and_policy_order_do_not_change_output(self):
        first = target(state_ref="affect:a")
        second = target(state_ref="affect:b")
        a = self.engine.evaluate((first, second), policy(rule()), evaluated_at=NOW)
        b = self.engine.evaluate((second, first), policy(rule()), evaluated_at=NOW)
        self.assertEqual(a, b)

    def test_proposal_and_run_result_round_trip(self):
        result = self.engine.evaluate((target(),), policy(rule()), evaluated_at=NOW)
        restored = RegulationRunResult.from_dict(result.to_dict())
        self.assertEqual(restored, result)
        self.assertEqual(RegulationProposal.from_dict(result.proposals[0].to_dict()), result.proposals[0])

    def test_tampered_proposal_identifier_is_rejected(self):
        result = self.engine.evaluate((target(),), policy(rule()), evaluated_at=NOW)
        payload = result.proposals[0].to_dict()
        payload["reason_code"] = "changed.reason"
        with self.assertRaises(RegulationError):
            RegulationProposal.from_dict(payload)

    def test_tampered_algorithm_version_is_rejected(self):
        result = self.engine.evaluate((target(),), policy(rule()), evaluated_at=NOW)
        payload = result.proposals[0].to_dict()
        payload["algorithm_version"] = "efes-regulation-tampered"
        with self.assertRaises(RegulationError):
            RegulationProposal.from_dict(payload)

    def test_proposal_parameters_are_deeply_immutable(self):
        result = self.engine.evaluate((target(),), policy(rule()), evaluated_at=NOW)
        with self.assertRaises(TypeError):
            result.proposals[0].parameters["minimum"] = 0.0

    def test_proposal_ttl_is_explicit(self):
        result = self.engine.evaluate((target(),), policy(rule(), proposal_ttl_seconds=45), evaluated_at=NOW)
        self.assertEqual(result.proposals[0].expires_at - NOW, timedelta(seconds=45))

    def test_policy_proposal_bound_is_enforced(self):
        configured = policy(rule(), max_proposals=1)
        multiple = (target(state_ref="affect:a"), target(state_ref="affect:b"))
        with self.assertRaises(RegulationCapacityError):
            self.engine.evaluate(multiple, configured, evaluated_at=NOW)

    def test_result_rejects_unknown_serialized_fields(self):
        result = self.engine.evaluate((target(),), policy(rule()), evaluated_at=NOW)
        payload = result.to_dict()
        payload["surprise"] = True
        with self.assertRaises(RegulationError):
            RegulationRunResult.from_dict(payload)

    def test_schema_boolean_is_rejected(self):
        with self.assertRaises(RegulationCompatibilityError):
            RegulationDimensionSnapshot("valence", 0.2, EvidenceStatus.OBSERVED, ("event:x",), True)


if __name__ == "__main__":
    unittest.main()
