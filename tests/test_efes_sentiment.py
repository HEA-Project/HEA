"""I4 SentimentDisposition contract, policy, store and lifecycle tests."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    ContradictionMode,
    DispositionUpdate,
    EvidenceStatus,
    NonPersonalTarget,
    NonPersonalTargetRegistry,
    SentimentDirection,
    SentimentDisposition,
    SentimentDispositionError,
    SentimentDispositionSnapshot,
    SentimentDispositionStatus,
    SentimentEngine,
    SentimentEvidence,
    SentimentEvidenceError,
    SentimentEvaluationPolicy,
    SentimentPolicyError,
    SentimentStance,
    SentimentStore,
    SentimentStoreCapacityError,
    SentimentStoreConflictError,
    SentimentTargetError,
    SentimentTargetKind,
)


NOW = datetime(2026, 12, 28, 16, 0, tzinfo=timezone.utc)


def make_registry(*, max_targets: int = 16):
    registry = NonPersonalTargetRegistry(max_targets=max_targets)
    target = registry.register(
        "project:hea",
        SentimentTargetKind.PROJECT,
        registered_by="registry.test",
        registered_at=NOW,
    )
    return registry, target


def make_policy(**overrides):
    values = {
        "policy_id": "policy:technical-disposition",
        "version": "1.0.0",
        "evidence_window_seconds": 3_600,
        "validity_seconds": 86_400,
        "allowed_statuses": (EvidenceStatus.OBSERVED, EvidenceStatus.DERIVED),
        "minimum_evidence_count": 1,
        "maximum_evidence_count": 16,
        "contradiction_mode": ContradictionMode.PRESERVE_AMBIVALENCE,
        "dominance_threshold": 0.25,
        "emit_valence": True,
        "emit_importance": True,
    }
    values.update(overrides)
    return SentimentEvaluationPolicy(**values)


def make_evidence(
    *,
    evidence_id="evidence:one",
    target_ref="project:hea",
    event_ref="event:one",
    direction=SentimentDirection.SUPPORTS,
    strength=0.8,
    status=EvidenceStatus.OBSERVED,
    observed_at=NOW - timedelta(minutes=5),
    provenance=None,
    importance=0.6,
):
    return SentimentEvidence(
        evidence_id=evidence_id,
        target_ref=target_ref,
        event_ref=event_ref,
        direction=direction,
        strength=strength,
        status=status,
        observed_at=observed_at,
        provenance=provenance or (event_ref, "source:fixture"),
        importance=importance,
    )


def make_update(
    *,
    registry=None,
    target=None,
    evidence=None,
    policy=None,
    previous_revision=None,
    evaluated_at=NOW,
):
    registry, target = (registry, target) if registry is not None else make_registry()
    if target is None:
        target = registry.resolve("project:hea")
    engine = SentimentEngine(registry)
    return engine.propose_update(
        target,
        evidence if evidence is not None else (make_evidence(),),
        policy or make_policy(),
        previous_revision=previous_revision,
        evaluated_at=evaluated_at,
    )


class TargetRegistryTests(unittest.TestCase):
    def test_registers_explicit_non_personal_target(self):
        registry, target = make_registry()
        self.assertEqual(registry.resolve(target.target_ref), target)
        self.assertEqual(registry.targets, (target,))

    def test_registry_returns_existing_identical_target(self):
        registry, target = make_registry()
        again = registry.register(
            target.target_ref,
            target.target_kind,
            registered_by="registry.test",
            registered_at=NOW,
        )
        self.assertIs(again, target)

    def test_re_registration_cannot_change_registration_metadata(self):
        registry, target = make_registry()
        with self.assertRaises(SentimentTargetError):
            registry.register(
                target.target_ref,
                target.target_kind,
                registered_by="another.registry",
                registered_at=NOW + timedelta(seconds=1),
            )

    def test_personal_namespaces_are_rejected(self):
        registry = NonPersonalTargetRegistry()
        for value in (
            "person:123", "user:123", "human:123", "account:123",
            "identity:123", "relationship:123", "customer:123",
            "project:user:123", "artifact/person/123",
        ):
            with self.subTest(target=value):
                with self.assertRaises(SentimentTargetError):
                    registry.register(
                        value, SentimentTargetKind.PROJECT,
                        registered_by="registry.test", registered_at=NOW,
                    )

    def test_free_form_or_unknown_target_is_rejected_by_engine(self):
        registry, _ = make_registry()
        engine = SentimentEngine(registry)
        with self.assertRaises(SentimentTargetError):
            engine.propose_update(
                "project:not-registered", (make_evidence(),), make_policy(),
                evaluated_at=NOW,
            )

    def test_target_from_another_registry_is_rejected(self):
        first, target = make_registry()
        second, _ = make_registry()
        with self.assertRaises(SentimentTargetError):
            SentimentEngine(second).propose_update(
                target, (make_evidence(),), make_policy(), evaluated_at=NOW
            )

    def test_target_kind_is_exhaustive_non_personal_enum(self):
        self.assertEqual(
            {item.value for item in SentimentTargetKind},
            {
                "concept", "project", "task", "software_component",
                "artifact", "technical_resource",
            },
        )

    def test_registry_capacity_is_bounded(self):
        registry, _ = make_registry(max_targets=1)
        with self.assertRaises(SentimentTargetError):
            registry.register(
                "task:another",
                SentimentTargetKind.TASK,
                registered_by="registry.test",
                registered_at=NOW,
            )

    def test_target_serialization_round_trip(self):
        _, target = make_registry()
        self.assertEqual(
            NonPersonalTarget.from_dict(target.to_dict()),
            target,
        )

    def test_target_serialization_rejects_unknown_fields(self):
        _, target = make_registry()
        data = target.to_dict()
        data["person_name"] = "not permitted"
        with self.assertRaises(SentimentTargetError):
            NonPersonalTarget.from_dict(data)


class SentimentEvidenceTests(unittest.TestCase):
    def test_evidence_is_structured_and_round_trips(self):
        evidence = make_evidence()
        self.assertEqual(SentimentEvidence.from_dict(evidence.to_dict()), evidence)
        self.assertFalse(hasattr(evidence, "text"))
        self.assertFalse(hasattr(evidence, "content"))

    def test_unknown_evidence_is_rejected(self):
        with self.assertRaises(SentimentEvidenceError):
            make_evidence(status=EvidenceStatus.UNKNOWN)

    def test_personal_or_wrong_target_is_not_silently_rewritten(self):
        with self.assertRaises(SentimentEvidenceError):
            make_evidence(target_ref="person:123")

    def test_provenance_must_contain_event_reference(self):
        with self.assertRaises(SentimentEvidenceError):
            make_evidence(provenance=("source:fixture",))

    def test_evidence_rejects_duplicate_provenance(self):
        with self.assertRaises(SentimentEvidenceError):
            make_evidence(provenance=("event:one", "event:one"))

    def test_evidence_rejects_non_finite_or_out_of_range_strength(self):
        for strength in (True, float("nan"), float("inf"), -0.1, 1.1):
            with self.subTest(strength=strength):
                with self.assertRaises(SentimentDispositionError):
                    make_evidence(strength=strength)

    def test_evidence_rejects_invalid_importance(self):
        with self.assertRaises(SentimentDispositionError):
            make_evidence(importance=1.1)

    def test_evidence_rejects_naive_timestamp(self):
        with self.assertRaises(SentimentDispositionError):
            make_evidence(observed_at=datetime(2026, 12, 28, 16, 0))

    def test_evidence_rejects_unknown_serialized_fields(self):
        data = make_evidence().to_dict()
        data["raw_text"] = "not permitted"
        with self.assertRaises(SentimentEvidenceError):
            SentimentEvidence.from_dict(data)


class SentimentPolicyTests(unittest.TestCase):
    def test_policy_serialization_round_trip(self):
        policy = make_policy()
        self.assertEqual(
            SentimentEvaluationPolicy.from_dict(policy.to_dict()),
            policy,
        )

    def test_policy_rejects_unknown_evidence_status(self):
        with self.assertRaises(SentimentPolicyError):
            make_policy(allowed_statuses=(EvidenceStatus.UNKNOWN,))

    def test_policy_rejects_empty_or_duplicate_allowed_statuses(self):
        for statuses in ((), (EvidenceStatus.OBSERVED, EvidenceStatus.OBSERVED)):
            with self.subTest(statuses=statuses):
                with self.assertRaises(SentimentPolicyError):
                    make_policy(allowed_statuses=statuses)

    def test_policy_rejects_invalid_evidence_window_and_expiry(self):
        for field, value in (
            ("evidence_window_seconds", 59),
            ("validity_seconds", 31_536_001),
            ("evidence_window_seconds", float("nan")),
            ("validity_seconds", True),
        ):
            with self.subTest(field=field, value=value):
                with self.assertRaises(SentimentPolicyError):
                    make_policy(**{field: value})

    def test_policy_rejects_inconsistent_evidence_counts(self):
        with self.assertRaises(SentimentPolicyError):
            make_policy(minimum_evidence_count=3, maximum_evidence_count=2)

    def test_policy_rejects_unknown_contradiction_mode(self):
        with self.assertRaises(SentimentPolicyError):
            make_policy(contradiction_mode="choose_for_me")

    def test_policy_rejects_dominance_threshold_outside_range(self):
        with self.assertRaises(SentimentPolicyError):
            make_policy(dominance_threshold=0.0)


class SentimentEngineTests(unittest.TestCase):
    def setUp(self):
        self.registry, self.target = make_registry()
        self.engine = SentimentEngine(self.registry)
        self.policy = make_policy()

    def evaluate(self, evidence, **kwargs):
        return self.engine.propose_update(
            self.target, evidence, kwargs.pop("policy", self.policy),
            evaluated_at=kwargs.pop("evaluated_at", NOW),
            **kwargs,
        ).disposition

    def test_single_positive_direction_creates_positive_disposition(self):
        disposition = self.evaluate((make_evidence(),))
        self.assertIs(disposition.stance, SentimentStance.POSITIVE)
        self.assertIs(disposition.status, SentimentDispositionStatus.ACTIVE)
        self.assertEqual(disposition.evidence_status, EvidenceStatus.OBSERVED)
        self.assertAlmostEqual(disposition.valence, 1.0)
        self.assertEqual(disposition.importance, 0.6)

    def test_single_negative_direction_creates_negative_disposition(self):
        disposition = self.evaluate((
            make_evidence(direction=SentimentDirection.OPPOSES),
        ))
        self.assertIs(disposition.stance, SentimentStance.NEGATIVE)
        self.assertAlmostEqual(disposition.valence, -1.0)

    def test_known_opposing_evidence_is_ambivalent_by_default(self):
        disposition = self.evaluate((
            make_evidence(evidence_id="evidence:positive"),
            make_evidence(
                evidence_id="evidence:negative",
                event_ref="event:two",
                direction=SentimentDirection.OPPOSES,
                strength=0.7,
                provenance=("event:two", "source:fixture"),
            ),
        ))
        self.assertIs(disposition.stance, SentimentStance.AMBIVALENT)
        self.assertEqual(set(disposition.supporting_event_refs), {"event:one", "event:two"})

    def test_zero_strength_evidence_does_not_create_a_direction(self):
        disposition = self.evaluate((
            make_evidence(strength=0.0),
        ))
        self.assertIs(disposition.stance, SentimentStance.UNRESOLVED)
        self.assertIs(disposition.evidence_status, EvidenceStatus.OBSERVED)
        self.assertIsNone(disposition.valence)

    def test_unresolved_is_distinct_from_ambivalent(self):
        disposition = self.evaluate(
            (make_evidence(),),
            policy=make_policy(minimum_evidence_count=2),
        )
        self.assertIs(disposition.stance, SentimentStance.UNRESOLVED)
        self.assertIs(disposition.evidence_status, EvidenceStatus.UNKNOWN)
        self.assertEqual(disposition.supporting_event_refs, ())

    def test_dominant_direction_policy_resolves_contradictory_evidence(self):
        disposition = self.evaluate(
            (
                make_evidence(evidence_id="evidence:positive", strength=0.95),
                make_evidence(
                    evidence_id="evidence:negative",
                    event_ref="event:two",
                    direction=SentimentDirection.OPPOSES,
                    strength=0.05,
                    provenance=("event:two", "source:fixture"),
                ),
            ),
            policy=make_policy(
                contradiction_mode=ContradictionMode.DOMINANT_DIRECTION,
                dominance_threshold=0.5,
            ),
        )
        self.assertIs(disposition.stance, SentimentStance.POSITIVE)

    def test_dominant_direction_policy_can_remain_unresolved(self):
        disposition = self.evaluate(
            (
                make_evidence(evidence_id="evidence:positive", strength=0.55),
                make_evidence(
                    evidence_id="evidence:negative",
                    event_ref="event:two",
                    direction=SentimentDirection.OPPOSES,
                    strength=0.45,
                    provenance=("event:two", "source:fixture"),
                ),
            ),
            policy=make_policy(
                contradiction_mode=ContradictionMode.DOMINANT_DIRECTION,
                dominance_threshold=0.5,
            ),
        )
        self.assertIs(disposition.stance, SentimentStance.UNRESOLVED)

    def test_unresolved_contradiction_mode_is_explicit(self):
        disposition = self.evaluate(
            (
                make_evidence(evidence_id="evidence:positive"),
                make_evidence(
                    evidence_id="evidence:negative",
                    event_ref="event:two",
                    direction=SentimentDirection.OPPOSES,
                    provenance=("event:two", "source:fixture"),
                ),
            ),
            policy=make_policy(contradiction_mode=ContradictionMode.UNRESOLVED),
        )
        self.assertIs(disposition.stance, SentimentStance.UNRESOLVED)
        self.assertIs(disposition.evidence_status, EvidenceStatus.OBSERVED)

    def test_evidence_window_discards_old_evidence(self):
        disposition = self.evaluate((
            make_evidence(observed_at=NOW - timedelta(days=2)),
        ))
        self.assertIs(disposition.stance, SentimentStance.UNRESOLVED)
        self.assertEqual(disposition.supporting_event_refs, ())

    def test_disallowed_inferred_evidence_is_not_used(self):
        disposition = self.evaluate((
            make_evidence(status=EvidenceStatus.INFERRED),
        ))
        self.assertIs(disposition.stance, SentimentStance.UNRESOLVED)

    def test_inferred_evidence_status_is_preserved_when_allowed(self):
        disposition = self.evaluate(
            (make_evidence(status=EvidenceStatus.INFERRED),),
            policy=make_policy(
                allowed_statuses=(EvidenceStatus.OBSERVED, EvidenceStatus.INFERRED)
            ),
        )
        self.assertIs(disposition.evidence_status, EvidenceStatus.INFERRED)

    def test_mixed_evidence_propagates_least_certain_status(self):
        disposition = self.evaluate(
            (
                make_evidence(status=EvidenceStatus.OBSERVED),
                make_evidence(
                    evidence_id="evidence:derived",
                    event_ref="event:two",
                    status=EvidenceStatus.DERIVED,
                    provenance=("event:two", "source:derived"),
                ),
            ),
            policy=make_policy(
                allowed_statuses=(EvidenceStatus.OBSERVED, EvidenceStatus.DERIVED)
            ),
        )
        self.assertIs(disposition.evidence_status, EvidenceStatus.DERIVED)

    def test_future_evidence_is_rejected(self):
        with self.assertRaises(SentimentEvidenceError):
            self.evaluate((
                make_evidence(observed_at=NOW + timedelta(seconds=1)),
            ))

    def test_evidence_for_another_target_is_rejected(self):
        with self.assertRaises(SentimentEvidenceError):
            self.evaluate((make_evidence(target_ref="task:other"),))

    def test_duplicate_evidence_ids_are_rejected(self):
        with self.assertRaises(SentimentEvidenceError):
            self.evaluate((
                make_evidence(event_ref="event:one"),
                make_evidence(event_ref="event:two", provenance=("event:two",)),
            ))

    def test_evidence_batch_is_bounded(self):
        policy = make_policy(maximum_evidence_count=2)
        values = tuple(
            make_evidence(
                evidence_id=f"evidence:{index}",
                event_ref=f"event:{index}",
                provenance=(f"event:{index}",),
            )
            for index in range(3)
        )
        with self.assertRaises(SentimentEvidenceError):
            self.evaluate(values, policy=policy)

    def test_valence_and_importance_are_policy_controlled(self):
        default = self.evaluate((make_evidence(),))
        disabled = self.evaluate(
            (make_evidence(),),
            policy=make_policy(emit_valence=False, emit_importance=False),
        )
        self.assertIsNotNone(default.valence)
        self.assertIsNotNone(default.importance)
        self.assertIsNone(disabled.valence)
        self.assertIsNone(disabled.importance)

    def test_importance_is_omitted_when_any_evidence_lacks_it(self):
        disposition = self.evaluate((
            make_evidence(evidence_id="evidence:with-importance"),
            make_evidence(
                evidence_id="evidence:no-importance",
                event_ref="event:two",
                provenance=("event:two",),
                importance=None,
            ),
        ))
        self.assertIsNone(disposition.importance)

    def test_confidence_is_not_fabricated(self):
        disposition = self.evaluate((make_evidence(),))
        self.assertIsNone(disposition.confidence)

    def test_same_identity_and_input_produces_same_disposition(self):
        first = self.evaluate((make_evidence(),))
        second = self.evaluate((make_evidence(),))
        self.assertEqual(first, second)

    def test_policy_version_changes_disposition_identity(self):
        first = self.evaluate((make_evidence(),))
        next_policy = make_policy(version="2.0.0")
        second = self.evaluate((make_evidence(),), policy=next_policy)
        self.assertNotEqual(first.disposition_id, second.disposition_id)

    def test_previous_revision_increments_revision(self):
        previous = self.evaluate((make_evidence(),))
        next_evidence = make_evidence(
            evidence_id="evidence:two",
            event_ref="event:two",
            observed_at=NOW + timedelta(seconds=2),
            provenance=("event:two",),
        )
        next_disposition = self.evaluate(
            (next_evidence,),
            previous_revision=previous,
            evaluated_at=NOW + timedelta(seconds=5),
        )
        self.assertEqual(next_disposition.disposition_id, previous.disposition_id)
        self.assertEqual(next_disposition.revision, 2)
        self.assertEqual(next_disposition.created_at, previous.created_at)

    def test_previous_revision_from_another_target_is_rejected(self):
        other_target = self.registry.register(
            "task:another",
            SentimentTargetKind.TASK,
            registered_by="registry.test",
            registered_at=NOW,
        )
        previous = self.evaluate((make_evidence(),))
        with self.assertRaises(SentimentPolicyError):
            self.engine.propose_update(
                other_target,
                (make_evidence(target_ref=other_target.target_ref),),
                self.policy,
                previous_revision=previous,
                evaluated_at=NOW + timedelta(seconds=1),
            )

    def test_previous_revision_requires_newer_timestamp(self):
        previous = self.evaluate((make_evidence(),))
        with self.assertRaises(SentimentPolicyError):
            self.evaluate(
                (make_evidence(),),
                previous_revision=previous,
                evaluated_at=NOW,
            )

    def test_reactivation_requires_new_supporting_event(self):
        previous = replace(
            self.evaluate((make_evidence(),)),
            revision=2,
            status=SentimentDispositionStatus.RETRACTED,
            updated_at=NOW + timedelta(seconds=5),
            reason_code="operator:retract",
        )
        repeated_event = make_evidence(
            evidence_id="evidence:replayed",
            observed_at=NOW + timedelta(seconds=6),
        )
        with self.assertRaises(SentimentEvidenceError):
            self.evaluate(
                (repeated_event,),
                previous_revision=previous,
                evaluated_at=NOW + timedelta(seconds=7),
            )

    def test_disposition_contract_rejects_forged_identity(self):
        disposition = self.evaluate((make_evidence(),))
        with self.assertRaises(SentimentDispositionError):
            replace(disposition, disposition_id="disposition:forged")

    def test_disposition_contract_rejects_personal_target_namespace(self):
        disposition = self.evaluate((make_evidence(),))
        with self.assertRaises(SentimentTargetError):
            replace(disposition, target_ref="person:123")

    def test_disposition_round_trip_and_unknown_field_rejection(self):
        disposition = self.evaluate((make_evidence(),))
        self.assertEqual(
            SentimentDisposition.from_dict(disposition.to_dict()),
            disposition,
        )
        payload = disposition.to_dict()
        payload["raw_text"] = "unsafe"
        with self.assertRaises(SentimentDispositionError):
            SentimentDisposition.from_dict(payload)


class SentimentStoreTests(unittest.TestCase):
    def setUp(self):
        self.registry, self.target = make_registry()
        self.engine = SentimentEngine(self.registry)
        self.store = SentimentStore(self.registry)
        self.policy = make_policy()

    def update(self, *, previous=None, evidence=None, policy=None, at=NOW):
        return self.engine.propose_update(
            self.target,
            evidence if evidence is not None else (make_evidence(),),
            policy or self.policy,
            previous_revision=previous,
            evaluated_at=at,
        )

    def test_append_and_retrieve_initial_revision(self):
        update = self.update()
        receipt = self.store.append_revision(update)
        self.assertEqual(receipt.revision, 1)
        self.assertFalse(receipt.persisted)
        retrieved, = self.store.retrieve(self.target.target_ref)
        self.assertEqual(retrieved, update.disposition)

    def test_duplicate_append_is_idempotent(self):
        update = self.update()
        first = self.store.append_revision(update)
        duplicate = self.store.append_revision(update)
        self.assertFalse(first.duplicate)
        self.assertTrue(duplicate.duplicate)
        self.assertEqual(len(self.store.snapshot.entries), 1)

    def test_stale_revision_update_is_rejected(self):
        first_update = self.update()
        self.store.append_revision(first_update)
        previous, = self.store.retrieve(self.target.target_ref)
        one = make_evidence(
            evidence_id="evidence:two",
            event_ref="event:two",
            observed_at=NOW + timedelta(seconds=1),
            provenance=("event:two",),
        )
        two = make_evidence(
            evidence_id="evidence:three",
            event_ref="event:three",
            observed_at=NOW + timedelta(seconds=1),
            provenance=("event:three",),
        )
        update_a = self.update(previous=previous, evidence=(one,), at=NOW + timedelta(seconds=2))
        update_b = self.update(previous=previous, evidence=(two,), at=NOW + timedelta(seconds=2))
        self.store.append_revision(update_a)
        with self.assertRaises(SentimentStoreConflictError):
            self.store.append_revision(update_b)
        self.assertEqual(len(self.store.snapshot.entries), 2)

    def test_revision_history_is_retained_and_old_status_is_superseded_on_read(self):
        first = self.update()
        self.store.append_revision(first)
        previous, = self.store.retrieve(self.target.target_ref)
        next_evidence = make_evidence(
            evidence_id="evidence:two",
            event_ref="event:two",
            observed_at=NOW + timedelta(seconds=1),
            provenance=("event:two",),
        )
        second = self.update(
            previous=previous,
            evidence=(next_evidence,),
            at=NOW + timedelta(seconds=2),
        )
        self.store.append_revision(second)
        history = self.store.retrieve(
            self.target.target_ref, include_history=True
        )
        self.assertEqual(len(history), 2)
        self.assertIs(history[0].status, SentimentDispositionStatus.SUPERSEDED)
        self.assertIs(history[1].status, SentimentDispositionStatus.ACTIVE)

    def test_get_history_returns_all_immutable_revisions(self):
        first = self.update()
        self.store.append_revision(first)
        second_evidence = make_evidence(
            evidence_id="evidence:two",
            event_ref="event:two",
            observed_at=NOW + timedelta(seconds=1),
            provenance=("event:two",),
        )
        previous, = self.store.retrieve(self.target.target_ref)
        second = self.update(
            previous=previous,
            evidence=(second_evidence,),
            at=NOW + timedelta(seconds=2),
        )
        self.store.append_revision(second)
        history = self.store.get_history(first.disposition.disposition_id)
        self.assertEqual([item.revision for item in history], [1, 2])
        self.assertIs(history[0].status, SentimentDispositionStatus.SUPERSEDED)

    def test_retract_creates_terminal_revision(self):
        initial = self.update()
        self.store.append_revision(initial)
        receipt = self.store.retract(
            initial.disposition.disposition_id,
            reason_code="operator:retract",
            retracted_at=NOW + timedelta(seconds=1),
        )
        self.assertIs(receipt.status, SentimentDispositionStatus.RETRACTED)
        latest, = self.store.retrieve(self.target.target_ref)
        self.assertIs(latest.status, SentimentDispositionStatus.RETRACTED)
        self.assertEqual(latest.revision, 2)

    def test_expire_due_creates_expired_revision(self):
        initial = self.update(
            policy=make_policy(validity_seconds=60)
        )
        self.store.append_revision(initial)
        expired_at = NOW + timedelta(seconds=60)
        receipts = self.store.expire_due(at=expired_at)
        self.assertEqual(len(receipts), 1)
        self.assertIs(receipts[0].status, SentimentDispositionStatus.EXPIRED)
        latest, = self.store.retrieve(self.target.target_ref)
        self.assertIs(latest.status, SentimentDispositionStatus.EXPIRED)
        self.assertEqual(latest.reason_code, "validity_elapsed")

    def test_retrieve_can_report_read_time_expiry_without_mutation(self):
        initial = self.update(policy=make_policy(validity_seconds=60))
        self.store.append_revision(initial)
        latest, = self.store.retrieve(
            self.target.target_ref,
            at=NOW + timedelta(seconds=60),
        )
        self.assertIs(latest.status, SentimentDispositionStatus.EXPIRED)
        self.assertEqual(len(self.store.snapshot.entries), 1)

    def test_expire_is_idempotent(self):
        initial = self.update(policy=make_policy(validity_seconds=60))
        self.store.append_revision(initial)
        expired_at = NOW + timedelta(seconds=60)
        self.assertEqual(len(self.store.expire_due(at=expired_at)), 1)
        self.assertEqual(self.store.expire_due(at=expired_at), ())

    def test_export_target_returns_canonical_snapshot(self):
        initial = self.update()
        self.store.append_revision(initial)
        export = self.store.export_target(self.target.target_ref)
        self.assertEqual(len(export.entries), 1)
        self.assertEqual(
            SentimentDispositionSnapshot.from_dict(export.to_dict()),
            export,
        )

    def test_reactivation_after_expiry_requires_new_event(self):
        short_policy = make_policy(validity_seconds=60)
        first = self.update(policy=short_policy)
        self.store.append_revision(first)
        expiry = NOW + timedelta(seconds=60)
        self.store.expire_due(at=expiry)
        previous, = self.store.retrieve(self.target.target_ref)
        stale_evidence = make_evidence(
            evidence_id="evidence:old-replay",
            observed_at=expiry + timedelta(seconds=2),
        )
        with self.assertRaises(SentimentEvidenceError):
            self.update(
                previous=previous,
                evidence=(stale_evidence,),
                policy=short_policy,
                at=expiry + timedelta(seconds=3),
            )
        new_evidence = make_evidence(
            evidence_id="evidence:new-event",
            event_ref="event:new-event",
            observed_at=expiry + timedelta(seconds=2),
            provenance=("event:new-event", "source:new"),
        )
        reactivated = self.update(
            previous=previous,
            evidence=(new_evidence,),
            policy=short_policy,
            at=expiry + timedelta(seconds=3),
        )
        receipt = self.store.append_revision(reactivated)
        self.assertIs(receipt.status, SentimentDispositionStatus.ACTIVE)
        latest, = self.store.retrieve(self.target.target_ref)
        self.assertEqual(latest.revision, 3)

    def test_concurrent_retries_append_only_one_revision(self):
        from concurrent.futures import ThreadPoolExecutor

        update = self.update()
        with ThreadPoolExecutor(max_workers=8) as executor:
            receipts = list(executor.map(
                lambda _index: self.store.append_revision(update), range(24)
            ))
        self.assertEqual(sum(not item.duplicate for item in receipts), 1)
        self.assertEqual(sum(item.duplicate for item in receipts), 23)
        self.assertEqual(len(self.store.snapshot.entries), 1)

    def test_delete_all_clears_in_memory_history(self):
        self.store.append_revision(self.update())
        self.assertTrue(self.store.delete_all())
        self.assertEqual(self.store.snapshot.entries, ())
        self.assertFalse(self.store.delete_all())

    def test_target_must_be_registered_for_retrieval(self):
        with self.assertRaises(SentimentTargetError):
            self.store.retrieve("project:unknown")

    def test_store_caps_revisions_per_disposition(self):
        store = SentimentStore(self.registry)
        update = self.update()
        store.append_revision(update)
        current, = store.retrieve(self.target.target_ref)
        for revision in range(2, 129):
            at = NOW + timedelta(seconds=revision)
            evidence = make_evidence(
                evidence_id=f"evidence:{revision}",
                event_ref=f"event:{revision}",
                observed_at=at,
                provenance=(f"event:{revision}",),
            )
            next_update = self.update(
                previous=current, evidence=(evidence,), at=at
            )
            store.append_revision(next_update)
            current, = store.retrieve(self.target.target_ref)
        at = NOW + timedelta(seconds=129)
        final_evidence = make_evidence(
            evidence_id="evidence:129",
            event_ref="event:129",
            observed_at=at,
            provenance=("event:129",),
        )
        final_update = self.update(
            previous=current, evidence=(final_evidence,), at=at
        )
        with self.assertRaises(SentimentStoreCapacityError):
            store.append_revision(final_update)


class SentimentSnapshotTests(unittest.TestCase):
    def test_snapshot_rejects_non_contiguous_revisions(self):
        first = make_update().disposition
        third = replace(first, revision=3, updated_at=NOW + timedelta(seconds=2))
        with self.assertRaises(SentimentDispositionError):
            SentimentDispositionSnapshot((first, third))

    def test_disposition_id_binds_target_and_policy_version(self):
        first = make_update().disposition
        with self.assertRaises(SentimentDispositionError):
            replace(
                first,
                policy_version="2.0.0",
                revision=2,
                updated_at=NOW + timedelta(seconds=2),
            )

    def test_snapshot_rejects_unknown_fields(self):
        snapshot = SentimentDispositionSnapshot((make_update().disposition,))
        payload = snapshot.to_dict()
        payload["unexpected"] = True
        with self.assertRaises(SentimentDispositionError):
            SentimentDispositionSnapshot.from_dict(payload)


if __name__ == "__main__":
    unittest.main()
