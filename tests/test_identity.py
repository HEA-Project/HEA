"""Evidence-linked technical identity tests using synthetic memory only."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from hea.identity import (
    ClaimStatus,
    ClaimType,
    EvidenceReference,
    EvidenceRelation,
    IdentityClaim,
    IdentityConflictError,
    IdentityEngine,
    IdentityError,
    IdentityEvidenceError,
    IdentityPolicy,
    IdentityProposal,
    IdentityValidationError,
)
from hea.memory import EncryptedMemoryStore, KDFParameters, MemoryKind


FAST_KDF = KDFParameters(time_cost=1, memory_cost_kib=8192, parallelism=1)
PASSPHRASE = "synthetic-identity-test-passphrase"


class IdentityEngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "identity.sqlite3"
        self.memory = EncryptedMemoryStore.create(self.db_path, PASSPHRASE, kdf=FAST_KDF)
        self.engine = IdentityEngine(
            self.memory,
            policy=IdentityPolicy(min_support_records=2, min_observation_days=1, min_confidence=0.75),
        )

    def tearDown(self):
        self.memory.close()
        self.temp.cleanup()

    def add_evidence(self, *, kind=MemoryKind.EPISODIC, confidence=0.95, sensitivity="INTERNAL", content="synthetic runtime observation"):
        return self.memory.add(
            kind,
            content,
            source="synthetic.identity.test",
            confidence=confidence,
            importance=0.3,
            sensitivity=sensitivity,
            tags=("synthetic", "identity-evidence"),
        )

    def proposal(self, *records, value="Python 3.11+", attribute="runtime.python", claim_type=ClaimType.CONFIGURATION):
        refs = tuple(EvidenceReference(record.record_id, record.version) for record in records)
        return IdentityProposal(claim_type=claim_type, attribute=attribute, value=value, evidence=refs)

    def test_accepts_claim_with_two_distinct_support_records(self):
        first, second = self.add_evidence(), self.add_evidence()
        claim, assessment = self.engine.submit(self.proposal(first, second))
        self.assertTrue(assessment.accepted)
        self.assertEqual(assessment.supporting_records, 2)
        self.assertEqual(claim.status, ClaimStatus.ACTIVE)
        self.assertEqual(self.engine.by_attribute("runtime.python"), claim)

    def test_claim_persists_in_encrypted_autobiographical_store(self):
        first, second = self.add_evidence(), self.add_evidence()
        claim, _ = self.engine.submit(self.proposal(first, second))
        stored = self.memory.list_records(kind=MemoryKind.AUTOBIOGRAPHICAL, query="hea.identity.claim.v1")
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0].sensitivity, "INTERNAL")
        self.assertEqual(IdentityClaim.from_payload(__import__("json").loads(stored[0].content)), claim)

    def test_reload_reconstructs_profile_from_encrypted_memory(self):
        first, second = self.add_evidence(), self.add_evidence()
        claim, _ = self.engine.submit(self.proposal(first, second))
        reloaded = IdentityEngine(self.memory, policy=self.engine.policy)
        self.assertEqual(reloaded.get(claim.claim_id), claim)

    def test_insufficient_support_records_are_rejected(self):
        with self.assertRaises(IdentityEvidenceError):
            self.engine.submit(self.proposal(self.add_evidence()))

    def test_default_policy_requires_two_observation_days(self):
        default_engine = IdentityEngine(self.memory)
        first, second = self.add_evidence(), self.add_evidence()
        assessment = default_engine.assess(self.proposal(first, second))
        self.assertFalse(assessment.accepted)
        self.assertIn("insufficient_observation_days", assessment.reasons)

    def test_low_confidence_evidence_is_rejected(self):
        first = self.add_evidence(confidence=0.5)
        second = self.add_evidence(confidence=0.5)
        assessment = self.engine.assess(self.proposal(first, second))
        self.assertFalse(assessment.accepted)
        self.assertIn("confidence_below_threshold", assessment.reasons)

    def test_strong_contradiction_reduces_confidence_and_rejects(self):
        first, second = self.add_evidence(), self.add_evidence()
        contradiction = self.add_evidence(confidence=1.0)
        refs = (
            EvidenceReference(first.record_id, first.version, EvidenceRelation.SUPPORTS),
            EvidenceReference(second.record_id, second.version, EvidenceRelation.SUPPORTS),
            EvidenceReference(contradiction.record_id, contradiction.version, EvidenceRelation.CONTRADICTS),
        )
        assessment = self.engine.assess(IdentityProposal(ClaimType.CONFIGURATION, "runtime.python", "Python 3.11+", refs))
        self.assertFalse(assessment.accepted)
        self.assertIn("contradictory_evidence_is_at_least_as_strong", assessment.reasons)

    def test_secret_evidence_is_forbidden(self):
        first, second = self.add_evidence(), self.add_evidence(sensitivity="SECRET")
        with self.assertRaises(IdentityEvidenceError):
            self.engine.assess(self.proposal(first, second))

    def test_only_episodic_semantic_or_procedural_evidence_is_allowed(self):
        first = self.add_evidence()
        second = self.add_evidence(kind=MemoryKind.AUTOBIOGRAPHICAL)
        with self.assertRaises(IdentityEvidenceError):
            self.engine.assess(self.proposal(first, second))

    def test_missing_evidence_reference_is_rejected(self):
        first = self.add_evidence()
        missing = EvidenceReference(str(uuid4()), 1)
        proposal = IdentityProposal(ClaimType.CONFIGURATION, "runtime.python", "Python 3.11+", (
            EvidenceReference(first.record_id, 1), missing,
        ))
        with self.assertRaises(IdentityEvidenceError):
            self.engine.assess(proposal)

    def test_duplicate_reference_cannot_be_relabelled_as_contradiction(self):
        first, second = self.add_evidence(), self.add_evidence()
        refs = (
            EvidenceReference(first.record_id, first.version, EvidenceRelation.SUPPORTS),
            EvidenceReference(first.record_id, first.version, EvidenceRelation.CONTRADICTS),
            EvidenceReference(second.record_id, second.version, EvidenceRelation.SUPPORTS),
        )
        with self.assertRaises(IdentityValidationError):
            IdentityProposal(ClaimType.CONFIGURATION, "runtime.python", "Python 3.11+", refs)

    def test_only_one_version_of_a_memory_record_can_be_referenced(self):
        first, second = self.add_evidence(), self.add_evidence()
        refs = (
            EvidenceReference(first.record_id, 1),
            EvidenceReference(first.record_id, 2),
            EvidenceReference(second.record_id, 1),
        )
        with self.assertRaises(IdentityValidationError):
            IdentityProposal(ClaimType.CONFIGURATION, "runtime.python", "Python 3.11+", refs)

    def test_attribute_path_is_strictly_validated(self):
        for attribute in ("Runtime.python", "runtime..python", "runtime.", "runtime/python", "a.b.c_"):
            with self.subTest(attribute=attribute), self.assertRaises(IdentityValidationError):
                IdentityProposal(ClaimType.CONFIGURATION, attribute, "x", (EvidenceReference(str(uuid4()), 1),))

    def test_same_attribute_cannot_change_value_without_revision(self):
        first, second = self.add_evidence(), self.add_evidence()
        claim, _ = self.engine.submit(self.proposal(first, second))
        third, fourth = self.add_evidence(), self.add_evidence()
        with self.assertRaises(IdentityConflictError):
            self.engine.submit(self.proposal(third, fourth, value="Python 3.12+"))
        self.assertEqual(self.engine.get(claim.claim_id).value, "Python 3.11+")

    def test_same_value_submission_merges_evidence_and_increments_revision(self):
        a, b, c, d = [self.add_evidence() for _ in range(4)]
        first, _ = self.engine.submit(self.proposal(a, b))
        second, assessment = self.engine.submit(self.proposal(c, d))
        self.assertEqual(second.claim_id, first.claim_id)
        self.assertEqual(second.revision, 2)
        self.assertEqual(len(second.evidence), 4)
        self.assertTrue(assessment.accepted)

    def test_repeating_exact_same_evidence_is_idempotent(self):
        first, second = self.add_evidence(), self.add_evidence()
        proposal = self.proposal(first, second)
        claim, _ = self.engine.submit(proposal)
        repeated, _ = self.engine.submit(proposal)
        self.assertEqual(repeated, claim)
        self.assertEqual(repeated.revision, 1)
        self.assertEqual(self.memory.history(self.engine._record_ids[claim.claim_id])[-1].version, 1)

    def test_revision_requires_same_type_and_attribute(self):
        first, second = self.add_evidence(), self.add_evidence()
        claim, _ = self.engine.submit(self.proposal(first, second))
        third, fourth = self.add_evidence(), self.add_evidence()
        wrong = self.proposal(third, fourth, attribute="runtime.python.version")
        with self.assertRaises(IdentityConflictError):
            self.engine.revise(claim.claim_id, wrong)

    def test_revision_requires_fresh_support_and_increments_revision(self):
        first, second = self.add_evidence(), self.add_evidence()
        claim, _ = self.engine.submit(self.proposal(first, second))
        third, fourth = self.add_evidence(), self.add_evidence()
        revised, assessment = self.engine.revise(
            claim.claim_id,
            self.proposal(third, fourth, value="Python 3.12+"),
        )
        self.assertTrue(assessment.accepted)
        self.assertEqual(revised.revision, 2)
        self.assertEqual(revised.value, "Python 3.12+")

    def test_revision_cannot_reuse_previous_evidence(self):
        first, second = self.add_evidence(), self.add_evidence()
        claim, _ = self.engine.submit(self.proposal(first, second))
        with self.assertRaises(IdentityEvidenceError):
            self.engine.revise(claim.claim_id, self.proposal(first, second, value="Python 3.12+"))
        self.assertEqual(self.engine.get(claim.claim_id).value, "Python 3.11+")

    def test_retire_is_persisted_and_removed_from_active_lookup(self):
        first, second = self.add_evidence(), self.add_evidence()
        claim, _ = self.engine.submit(self.proposal(first, second))
        retired = self.engine.retire(claim.claim_id)
        self.assertEqual(retired.status, ClaimStatus.RETIRED)
        self.assertIsNone(self.engine.by_attribute("runtime.python"))
        reloaded = IdentityEngine(self.memory, policy=self.engine.policy)
        self.assertEqual(reloaded.get(claim.claim_id).status, ClaimStatus.RETIRED)

    def test_claim_is_invalidated_when_a_referenced_record_is_forgotten(self):
        first, second = self.add_evidence(), self.add_evidence()
        claim, _ = self.engine.submit(self.proposal(first, second))
        self.memory.forget(first.record_id)
        reloaded = IdentityEngine(self.memory, policy=self.engine.policy)
        loaded = reloaded.get(claim.claim_id)
        self.assertEqual(loaded.status, ClaimStatus.INVALIDATED)
        self.assertEqual(len(reloaded.invalidated_claims), 1)
        self.assertIsNone(reloaded.by_attribute("runtime.python"))

    def test_reload_revalidates_stored_confidence_against_evidence(self):
        import json
        first, second = self.add_evidence(), self.add_evidence()
        claim, _ = self.engine.submit(self.proposal(first, second))
        identity_record_id = self.engine._record_ids[claim.claim_id]
        stored = self.memory.get(identity_record_id)
        payload = json.loads(stored.content)
        payload["confidence"] = 0.1
        self.memory.update(
            identity_record_id,
            json.dumps(payload, separators=(",", ":")),
            source=stored.source,
            confidence=stored.confidence,
            importance=stored.importance,
            sensitivity=stored.sensitivity,
            tags=stored.tags,
        )
        reloaded = IdentityEngine(self.memory, policy=self.engine.policy)
        self.assertEqual(reloaded.get(claim.claim_id).status, ClaimStatus.INVALIDATED)

    def test_invalidated_claim_can_be_explicitly_retired(self):
        first, second = self.add_evidence(), self.add_evidence()
        claim, _ = self.engine.submit(self.proposal(first, second))
        self.memory.forget(first.record_id)
        reloaded = IdentityEngine(self.memory, policy=self.engine.policy)
        retired = reloaded.retire(claim.claim_id)
        self.assertEqual(retired.status, ClaimStatus.RETIRED)
        after = IdentityEngine(self.memory, policy=self.engine.policy)
        self.assertEqual(after.get(claim.claim_id).status, ClaimStatus.RETIRED)

    def test_failed_initial_persistence_does_not_mutate_live_profile(self):
        first, second = self.add_evidence(), self.add_evidence()
        with patch.object(self.memory, "add", side_effect=OSError("synthetic write failure")):
            with self.assertRaises(IdentityError):
                self.engine.submit(self.proposal(first, second))
        self.assertEqual(self.engine.claims, ())

    def test_failed_revision_does_not_replace_live_claim(self):
        first, second = self.add_evidence(), self.add_evidence()
        claim, _ = self.engine.submit(self.proposal(first, second))
        third, fourth = self.add_evidence(), self.add_evidence()
        with patch.object(self.memory, "update", side_effect=OSError("synthetic update failure")):
            with self.assertRaises(IdentityError):
                self.engine.revise(claim.claim_id, self.proposal(third, fourth, value="Python 3.12+"))
        self.assertEqual(self.engine.get(claim.claim_id).value, "Python 3.11+")
        self.assertEqual(self.engine.get(claim.claim_id).revision, 1)

    def test_claim_payload_rejects_unknown_schema(self):
        first, second = self.add_evidence(), self.add_evidence()
        claim, _ = self.engine.submit(self.proposal(first, second))
        payload = claim.to_payload()
        payload["schema_version"] = 999
        with self.assertRaises(IdentityValidationError):
            IdentityClaim.from_payload(payload)

    def test_claim_payload_rejects_non_integer_schema_versions(self):
        first, second = self.add_evidence(), self.add_evidence()
        claim, _ = self.engine.submit(self.proposal(first, second))
        for invalid in (True, 1.0, "1"):
            payload = claim.to_payload()
            payload["schema_version"] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(IdentityValidationError):
                IdentityClaim.from_payload(payload)

    def test_total_claim_limit_includes_retired_claims(self):
        limited = IdentityEngine(self.memory, policy=IdentityPolicy(
            min_support_records=2, min_observation_days=1, min_confidence=0.75, max_claims=1,
        ))
        a, b, c, d = [self.add_evidence() for _ in range(4)]
        claim, _ = limited.submit(self.proposal(a, b, attribute="runtime.python"))
        limited.retire(claim.claim_id)
        with self.assertRaises(IdentityError):
            limited.submit(self.proposal(c, d, attribute="runtime.platform"))


if __name__ == "__main__":
    unittest.main()
