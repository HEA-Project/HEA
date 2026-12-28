"""P10 encrypted persistence integration for I4 SentimentDisposition."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from hea.efes import (
    EFESStateKind,
    EFESStatePersistence,
    EFESStatePersistenceConfig,
    EFESStatePersistenceError,
    EFESStatePersistenceNotAllowedError,
    NonPersonalTargetRegistry,
    SentimentDirection,
    SentimentEngine,
    SentimentEvaluationPolicy,
    SentimentEvidence,
    SentimentStore,
    SentimentStorePersistenceError,
    SentimentDispositionSnapshot,
    SentimentTargetKind,
)
from hea.memory import EncryptedMemoryStore, KDFParameters


NOW = datetime(2026, 12, 28, 17, 0, tzinfo=timezone.utc)
PASSPHRASE = "synthetic-i4-persistence-passphrase"
FAST_KDF = KDFParameters(time_cost=1, memory_cost_kib=8192, parallelism=1)


def make_registry():
    registry = NonPersonalTargetRegistry()
    target = registry.register(
        "project:encrypted-disposition",
        SentimentTargetKind.PROJECT,
        registered_by="registry.persistence-test",
        registered_at=NOW,
    )
    return registry, target


def make_update(registry, target, *, previous=None, evidence_suffix="one", at=NOW):
    policy = SentimentEvaluationPolicy(
        policy_id="policy:persist-disposition",
        version="1.0.0",
        evidence_window_seconds=3600,
        validity_seconds=86_400,
        allowed_statuses=(
            __import__("hea.efes", fromlist=["EvidenceStatus"]).EvidenceStatus.OBSERVED,
        ),
    )
    evidence = SentimentEvidence(
        evidence_id=f"evidence:{evidence_suffix}",
        target_ref=target.target_ref,
        event_ref=f"event:{evidence_suffix}",
        direction=SentimentDirection.SUPPORTS,
        strength=0.75,
        status=policy.allowed_statuses[0],
        observed_at=at,
        provenance=(f"event:{evidence_suffix}", "source:persistence"),
        importance=0.4,
    )
    return SentimentEngine(registry).propose_update(
        target,
        (evidence,),
        policy,
        previous_revision=previous,
        evaluated_at=at + timedelta(seconds=1),
    )


class SentimentPersistenceFixture(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.db_path = Path(self.temporary.name) / "memory.sqlite3"
        self.memory = EncryptedMemoryStore.create(
            self.db_path, PASSPHRASE, kdf=FAST_KDF
        )
        self.addCleanup(self.memory.close)

    def adapter(self, *, kinds=None, max_state_bytes=262_144):
        return EFESStatePersistence(
            self.memory,
            EFESStatePersistenceConfig(
                allowed_kinds=kinds or (EFESStateKind.SENTIMENT_DISPOSITIONS,),
                retention_seconds=86_400,
                max_state_bytes=max_state_bytes,
            ),
            clock=lambda: NOW,
        )


class SentimentP10IntegrationTests(SentimentPersistenceFixture):
    def test_sentiment_kind_is_a_separate_explicit_p10_allowlist_entry(self):
        self.assertIn(EFESStateKind.SENTIMENT_DISPOSITIONS, tuple(EFESStateKind))
        adapter = self.adapter(kinds=(EFESStateKind.MOOD,))
        registry, _ = make_registry()
        with self.assertRaises(EFESStatePersistenceNotAllowedError):
            SentimentStore(registry, persistence=adapter)

    def test_p10_persistence_is_disabled_by_default(self):
        registry, target = make_registry()
        store = SentimentStore(registry)
        update = make_update(registry, target)
        receipt = store.append_revision(update)
        self.assertFalse(receipt.persisted)
        self.assertEqual(self.memory.record_count, 0)

    def test_encrypted_store_round_trip_preserves_revision_history(self):
        registry, target = make_registry()
        adapter = self.adapter()
        manager = SentimentStore(registry, persistence=adapter)
        first = make_update(registry, target)
        manager.append_revision(first)
        current, = manager.retrieve(target.target_ref)
        second = make_update(
            registry,
            target,
            previous=current,
            evidence_suffix="two",
            at=NOW + timedelta(seconds=5),
        )
        manager.append_revision(second)

        restored_adapter = self.adapter()
        restarted = SentimentStore(registry, persistence=restored_adapter)
        history = restarted.retrieve(target.target_ref, include_history=True)

        self.assertEqual(len(history), 2)
        self.assertEqual([item.revision for item in history], [1, 2])
        self.assertEqual(history[0].status.value, "superseded")
        self.assertEqual(history[1].status.value, "active")
        self.assertTrue(restarted.persisted)
        records = self.memory.list_records(
            query="hea.efes.state.persistence.v1:sentiment_dispositions",
            limit=10,
        )
        matching = [
            item for item in records
            if item.source == "hea.efes.state.persistence.v1:sentiment_dispositions"
        ]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0].sensitivity, "PRIVATE")

    def test_explicit_delete_removes_the_p10_logical_record_and_in_memory_state(self):
        registry, target = make_registry()
        adapter = self.adapter()
        manager = SentimentStore(registry, persistence=adapter)
        manager.append_revision(make_update(registry, target))
        self.assertEqual(self.memory.record_count, 1)

        self.assertTrue(manager.delete_all())
        self.assertEqual(manager.snapshot.entries, ())
        self.assertEqual(self.memory.record_count, 0)
        self.assertFalse(manager.delete_all())

    def test_delete_all_removes_persisted_empty_snapshot(self):
        registry, _ = make_registry()
        adapter = self.adapter()
        adapter.save(
            EFESStateKind.SENTIMENT_DISPOSITIONS,
            SentimentDispositionSnapshot(()),
        )
        manager = SentimentStore(registry, persistence=adapter)
        self.assertEqual(manager.snapshot.entries, ())
        self.assertTrue(manager.delete_all())
        self.assertEqual(self.memory.record_count, 0)

    def test_persistence_failure_does_not_commit_the_in_memory_revision(self):
        registry, target = make_registry()
        adapter = self.adapter()
        manager = SentimentStore(registry, persistence=adapter)
        update = make_update(registry, target)

        with mock.patch.object(
            adapter,
            "save",
            side_effect=EFESStatePersistenceError("synthetic failure"),
        ):
            with self.assertRaises(SentimentStorePersistenceError):
                manager.append_revision(update)

        self.assertEqual(manager.snapshot.entries, ())
        self.assertEqual(self.memory.record_count, 0)

    def test_p10_retention_expiry_remains_an_explicit_adapter_policy(self):
        registry, target = make_registry()
        adapter = EFESStatePersistence(
            self.memory,
            EFESStatePersistenceConfig(
                allowed_kinds=(EFESStateKind.SENTIMENT_DISPOSITIONS,),
                retention_seconds=60,
            ),
            clock=lambda: NOW,
        )
        manager = SentimentStore(registry, persistence=adapter)
        manager.append_revision(make_update(registry, target))
        self.assertIsNotNone(adapter.load(EFESStateKind.SENTIMENT_DISPOSITIONS))

    def test_allowlist_does_not_include_sentiment_kind_implicitly(self):
        adapter = self.adapter(kinds=(EFESStateKind.CORE_AFFECT,))
        self.assertFalse(adapter.allows(EFESStateKind.SENTIMENT_DISPOSITIONS))

    def test_encrypted_state_kind_has_a_distinct_record_source(self):
        registry, target = make_registry()
        manager = SentimentStore(registry, persistence=self.adapter())
        manager.append_revision(make_update(registry, target))
        record, = tuple(
            item for item in self.memory.list_records(
                query="sentiment_dispositions", limit=20
            )
            if item.source.endswith(":sentiment_dispositions")
        )
        self.assertIn("sentiment_dispositions", record.tags)
        self.assertEqual(record.sensitivity, "PRIVATE")


if __name__ == "__main__":
    unittest.main()
