"""P10 tests for encrypted, opt-in EFES state persistence and recovery."""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from threading import Barrier
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

from hea.core.config import HEAConfig, SecurityConfig
from hea.core.host import Host
from hea.core.modules import ModuleStartupError
from hea.efes import (
    AffectAxisKind,
    AffectAxisValue,
    AffectEngine,
    AffectSnapshot,
    AffectVector,
    AffectiveEvent,
    AppraisalCondition,
    ArbitrationPolicy,
    ConditionOperator,
    CoreAffectState,
    EncryptedMemoryAffectPersistence,
    EFESStateKind,
    EFESStatePersistence,
    EFESStatePersistenceCompatibilityError,
    EFESStatePersistenceConfig,
    EFESStatePersistenceConfigurationError,
    EFESStatePersistenceError,
    EFESStatePersistenceIntegrityError,
    EFESStatePersistenceNotAllowedError,
    EmotionGraph,
    EpisodeComponent,
    EpisodeComponentKind,
    EventProvenance,
    EvidenceStatus,
    MoodDynamics,
    MoodDynamicsConfig,
    MoodState,
    MotivationalEngine,
    ProposalInbox,
    ProposalInboxConfig,
    ProposalInboxError,
    ProposalInboxSnapshot,
    ProposalInboxSubmission,
    ProposalReviewStatus,
    TendencyArbitrator,
    TendencyKind,
    TendencyRule,
    build_payload_appraisal_engine,
    create_emotion_episode,
)
from hea.efes.host import (
    ProposalHostPersistenceError,
    ProposalReviewerAuthorizationError,
)
from hea.efes.persistence import (
    LEGACY_AFFECT_SOURCE,
    SOURCE_PREFIX,
)
from hea.memory import (
    EncryptedMemoryStore,
    IncorrectPassphraseError,
    KDFParameters,
    MemoryIntegrityError,
    MemoryKind,
    MemoryStoreError,
)
from hea.runtime import HEARuntime


UTC = timezone.utc
NOW = datetime(2026, 12, 27, 20, 0, tzinfo=UTC)
FAST_KDF = KDFParameters(time_cost=1, memory_cost_kib=8192, parallelism=1)
PASSPHRASE = "synthetic-p10-test-passphrase"


def make_result(
    *,
    ttl: float = 120.0,
    policy_id: str = "policy:persist",
    base: datetime | None = None,
    event_id: str = "event:persist",
):
    timestamp = base or (datetime.now(UTC) - timedelta(seconds=3))
    event = AffectiveEvent(
        event_id=event_id,
        event_type="appraisal.observation",
        source="fixture.persistence",
        occurred_at=timestamp,
        received_at=timestamp,
        payload={"appraisal": {"novelty": 0.9}},
        provenance=EventProvenance(
            "fixture.persistence", "synthetic", (f"fixture:{event_id}",)
        ),
    )
    appraisal = build_payload_appraisal_engine().evaluate(
        event, evaluated_at=timestamp
    )
    episode = create_emotion_episode(appraisal, episode_id="episode:persist")
    rule = TendencyRule(
        rule_id="rule:persist",
        version="1",
        kind=TendencyKind.REVIEW,
        conditions=(
            AppraisalCondition(
                "novelty", ConditionOperator.GREATER_THAN_OR_EQUAL, 0.5
            ),
        ),
        priority=0.6,
        urgency=0.4,
        ttl_seconds=ttl,
    )
    run = MotivationalEngine((rule,)).evaluate(
        appraisal.profile, episode, evaluated_at=timestamp + timedelta(seconds=1)
    )
    return TendencyArbitrator(
        ArbitrationPolicy(policy_id, "1", ())
    ).arbitrate(run, evaluated_at=timestamp + timedelta(seconds=2))


def make_inbox() -> ProposalInbox:
    return ProposalInbox(
        ProposalInboxConfig(
            "inbox:persist", "1", ("policy:persist",), max_pending=8
        )
    )


def populated_inbox() -> ProposalInbox:
    inbox = make_inbox()
    result = make_result()
    inbox.submit(result, submitted_at=result.evaluated_at + timedelta(seconds=1))
    return inbox


def make_core_affect() -> CoreAffectState:
    def axis(kind: AffectAxisKind, value: float) -> AffectAxisValue:
        return AffectAxisValue(
            kind,
            value,
            EvidenceStatus.OBSERVED,
            0.9,
            (f"fixture:{kind.value}",),
        )

    return CoreAffectState(
        state_id="core-affect:persist",
        source_event_id="event:persist",
        observed_at=NOW,
        valence=axis(AffectAxisKind.VALENCE, 0.4),
        arousal=axis(AffectAxisKind.AROUSAL, 0.6),
    )


MOOD_CONFIG = MoodDynamicsConfig(
    config_id="mood-config:persist",
    version="1",
    baseline_valence=0.0,
    baseline_arousal=0.2,
    valence_time_constant_seconds=5.0,
    arousal_time_constant_seconds=10.0,
)


def make_mood() -> MoodState:
    return MoodDynamics(MOOD_CONFIG).initialize(
        initialized_at=NOW, mood_id="mood:persist"
    )


def make_graph() -> EmotionGraph:
    component = EpisodeComponent(
        component_id="appraisal:novelty",
        kind=EpisodeComponentKind.APPRAISAL,
        name="novelty",
        source_ref="profile:persist",
        value={"value": 0.9, "status": "observed"},
        status=EvidenceStatus.OBSERVED,
        confidence=0.9,
        provenance=("fixture:persist",),
    )
    episode = create_emotion_episode(
        build_payload_appraisal_engine().evaluate(
            AffectiveEvent(
                event_id="event:persist",
                event_type="appraisal.observation",
                source="fixture.persistence",
                occurred_at=NOW,
                received_at=NOW,
                payload={"appraisal": {"novelty": 0.9}},
                provenance=EventProvenance(
                    "fixture.persistence",
                    "synthetic",
                    ("fixture:persist",),
                ),
            ),
            evaluated_at=NOW,
        ),
        episode_id="episode:persist",
    )
    return EmotionGraph.create(
        created_at=NOW, graph_id="graph:persist"
    ).add_episode(episode, added_at=NOW)


def all_kinds() -> tuple[EFESStateKind, ...]:
    return tuple(EFESStateKind)


class PersistenceFixture(unittest.TestCase):
    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self._temporary.cleanup)
        self.db_path = Path(self._temporary.name) / "memory.sqlite3"
        self.store = EncryptedMemoryStore.create(
            self.db_path, PASSPHRASE, kdf=FAST_KDF
        )
        self.addCleanup(self.store.close)

    def persistence(
        self,
        *,
        kinds: tuple[EFESStateKind, ...] | None = None,
        retirement: float = 86_400.0,
        max_state_bytes: int = 262_144,
        now: datetime | None = None,
    ) -> EFESStatePersistence:
        return EFESStatePersistence(
            self.store,
            EFESStatePersistenceConfig(
                allowed_kinds=kinds or all_kinds(),
                retention_seconds=retirement,
                max_state_bytes=max_state_bytes,
            ),
            clock=(lambda: now) if now is not None else None,
        )


class PersistenceConfigTests(unittest.TestCase):
    def test_allowlist_is_required_bounded_and_unique(self):
        for value in ((), [], ("core_affect",), "core_affect"):
            with self.subTest(value=value):
                with self.assertRaises(EFESStatePersistenceConfigurationError):
                    EFESStatePersistenceConfig(allowed_kinds=value)
        with self.assertRaises(EFESStatePersistenceConfigurationError):
            EFESStatePersistenceConfig(
                allowed_kinds=(
                    EFESStateKind.CORE_AFFECT,
                    EFESStateKind.CORE_AFFECT,
                )
            )

    def test_retention_and_size_are_bounded(self):
        for value in (True, 0, 59, 31_536_001, float("nan")):
            with self.subTest(retention=value):
                with self.assertRaises(EFESStatePersistenceConfigurationError):
                    EFESStatePersistenceConfig(
                        allowed_kinds=(EFESStateKind.MOOD,),
                        retention_seconds=value,
                    )
        for value in (True, 1023, 1_048_577):
            with self.subTest(size=value):
                with self.assertRaises(EFESStatePersistenceConfigurationError):
                    EFESStatePersistenceConfig(
                        allowed_kinds=(EFESStateKind.MOOD,),
                        max_state_bytes=value,
                    )

    def test_allowlist_is_sorted_and_membership_is_explicit(self):
        config = EFESStatePersistenceConfig(
            allowed_kinds=(EFESStateKind.PROPOSAL_INBOX, EFESStateKind.CORE_AFFECT)
        )
        self.assertEqual(
            config.allowed_kinds,
            (EFESStateKind.CORE_AFFECT, EFESStateKind.PROPOSAL_INBOX),
        )
        self.assertTrue(config.allows(EFESStateKind.CORE_AFFECT))
        self.assertFalse(config.allows(EFESStateKind.MOOD))


class PersistenceRoundTripTests(PersistenceFixture):
    def test_each_allowlisted_state_round_trips_encrypted(self):
        inbox = populated_inbox()
        cases = (
            (EFESStateKind.LEGACY_AFFECT, AffectEngine().snapshot),
            (EFESStateKind.CORE_AFFECT, make_core_affect()),
            (EFESStateKind.MOOD, make_mood()),
            (EFESStateKind.EMOTION_GRAPH, make_graph()),
            (EFESStateKind.PROPOSAL_INBOX, inbox.snapshot()),
        )
        persistence = self.persistence(now=NOW)
        for kind, state in cases:
            with self.subTest(kind=kind):
                receipt = persistence.save(kind, state)
                self.assertEqual(receipt.kind, kind)
                self.assertEqual(receipt.version, 1)
                self.assertEqual(persistence.load(kind), state)
                records = self.store.list_records(
                    kind=MemoryKind.EPISODIC,
                    query=f"{SOURCE_PREFIX}{kind.value}",
                    limit=10,
                )
                matching = [
                    item for item in records
                    if item.source == f"{SOURCE_PREFIX}{kind.value}"
                ]
                self.assertEqual(len(matching), 1)
                self.assertEqual(matching[0].sensitivity, "PRIVATE")
                self.assertIn("state", matching[0].tags)
                self.assertEqual(matching[0].version, 1)

    def test_save_reuses_a_pre_release_p10_record_id(self):
        kind = EFESStateKind.LEGACY_AFFECT
        state = AffectEngine().snapshot
        saved_at = NOW
        envelope = {
            "schema_version": 1,
            "kind": kind.value,
            "saved_at": saved_at.isoformat(),
            "expires_at": (saved_at + timedelta(days=1)).isoformat(),
            "state": state.to_payload(),
        }
        legacy_p10_record = self.store.add(
            MemoryKind.EPISODIC,
            json.dumps(envelope, separators=(",", ":")),
            source=f"{SOURCE_PREFIX}{kind.value}",
            confidence=1.0,
            importance=0.1,
            sensitivity="PRIVATE",
            tags=("efes", "state", kind.value, "schema-1"),
        )
        receipt = self.persistence(kinds=(kind,)).save(kind, state)
        self.assertEqual(receipt.record_id, legacy_p10_record.record_id)
        self.assertEqual(receipt.version, 2)
        self.assertEqual(
            len(self.store.history(legacy_p10_record.record_id)),
            2,
        )

    def test_concurrent_saves_from_separate_connections_use_one_record(self):
        kind = EFESStateKind.LEGACY_AFFECT
        second_store = EncryptedMemoryStore.open(self.db_path, PASSPHRASE)
        self.addCleanup(second_store.close)
        config = EFESStatePersistenceConfig(allowed_kinds=(kind,))
        adapters = (
            EFESStatePersistence(self.store, config),
            EFESStatePersistence(second_store, config),
        )
        barrier = Barrier(2)
        original_checks = []
        for adapter in adapters:
            original_check = adapter._require_single_record
            original_checks.append(original_check)

            def synchronized_check(requested_kind, original=original_check):
                found = original(requested_kind)
                barrier.wait(timeout=5)
                return found

            adapter._require_single_record = synchronized_check

        state = AffectEngine().snapshot
        with ThreadPoolExecutor(max_workers=2) as executor:
            receipts = tuple(
                executor.map(
                    lambda adapter: adapter.save(kind, state),
                    adapters,
                )
            )

        for adapter, original_check in zip(adapters, original_checks):
            adapter._require_single_record = original_check

        expected_source = f"{SOURCE_PREFIX}{kind.value}"
        records = tuple(
            record
            for record in self.store.list_records(
                kind=MemoryKind.EPISODIC,
                query=expected_source,
                limit=100,
            )
            if record.source == expected_source
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(receipts[0].record_id, receipts[1].record_id)
        self.assertEqual(
            [item.version for item in self.store.history(records[0].record_id)],
            [1, 2],
        )
        self.assertEqual(adapters[0].load(kind), state)

    def test_repeated_save_updates_one_record_version(self):
        persistence = self.persistence(now=NOW)
        state = make_core_affect()
        first = persistence.save(EFESStateKind.CORE_AFFECT, state)
        second = persistence.save(EFESStateKind.CORE_AFFECT, state)
        self.assertEqual(first.record_id, second.record_id)
        self.assertEqual(second.version, 2)
        records = self.store.list_records(
            kind=MemoryKind.EPISODIC,
            query=f"{SOURCE_PREFIX}{EFESStateKind.CORE_AFFECT.value}",
            limit=10,
        )
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].version, 2)
        self.assertEqual(persistence.load(EFESStateKind.CORE_AFFECT), state)

    def test_state_type_must_match_the_allowlisted_kind(self):
        persistence = self.persistence()
        with self.assertRaises(TypeError):
            persistence.save(EFESStateKind.CORE_AFFECT, make_mood())
        with self.assertRaises(TypeError):
            persistence.save(EFESStateKind.PROPOSAL_INBOX, make_inbox())

    def test_unlisted_kind_is_rejected_before_reading_or_writing(self):
        persistence = self.persistence(kinds=(EFESStateKind.CORE_AFFECT,))
        with self.assertRaises(EFESStatePersistenceNotAllowedError):
            persistence.save(EFESStateKind.MOOD, make_mood())
        with self.assertRaises(EFESStatePersistenceNotAllowedError):
            persistence.load(EFESStateKind.MOOD)
        with self.assertRaises(EFESStatePersistenceNotAllowedError):
            persistence.delete(EFESStateKind.MOOD)

    def test_state_id_is_not_visible_in_encrypted_database_bytes(self):
        persistence = self.persistence(now=NOW)
        persistence.save(EFESStateKind.CORE_AFFECT, make_core_affect())
        self.store.close()
        raw = self.db_path.read_bytes()
        self.assertNotIn(b"core-affect:persist", raw)
        self.assertNotIn(b"event:persist", raw)


class PersistenceLifecycleTests(PersistenceFixture):
    def test_delete_removes_all_versions(self):
        persistence = self.persistence(now=NOW)
        persistence.save(EFESStateKind.MOOD, make_mood())
        persistence.save(EFESStateKind.MOOD, make_mood())
        self.assertTrue(persistence.delete(EFESStateKind.MOOD))
        self.assertIsNone(persistence.load(EFESStateKind.MOOD))
        self.assertFalse(persistence.delete(EFESStateKind.MOOD))
        self.assertEqual(self.store.record_count, 0)

    def test_expired_state_is_not_returned_and_is_removed(self):
        clock = [NOW]
        persistence = EFESStatePersistence(
            self.store,
            EFESStatePersistenceConfig(
                allowed_kinds=(EFESStateKind.CORE_AFFECT,),
                retention_seconds=60.0,
            ),
            clock=lambda: clock[0],
        )
        persistence.save(EFESStateKind.CORE_AFFECT, make_core_affect())
        clock[0] = NOW + timedelta(seconds=60)
        self.assertIsNone(persistence.load(EFESStateKind.CORE_AFFECT))
        self.assertEqual(self.store.record_count, 0)

    def test_purge_expired_handles_multiple_kinds(self):
        clock = [NOW]
        persistence = EFESStatePersistence(
            self.store,
            EFESStatePersistenceConfig(
                allowed_kinds=(
                    EFESStateKind.CORE_AFFECT,
                    EFESStateKind.MOOD,
                ),
                retention_seconds=60.0,
            ),
            clock=lambda: clock[0],
        )
        persistence.save(EFESStateKind.CORE_AFFECT, make_core_affect())
        clock[0] = NOW + timedelta(seconds=30)
        persistence.save(EFESStateKind.MOOD, make_mood())
        clock[0] = NOW + timedelta(seconds=60)
        self.assertEqual(
            persistence.purge_expired(), (EFESStateKind.CORE_AFFECT,)
        )
        self.assertEqual(persistence.load(EFESStateKind.MOOD), make_mood())

    def test_failed_write_keeps_previous_committed_state(self):
        persistence = self.persistence(now=NOW)
        first = persistence.save(EFESStateKind.MOOD, make_mood())
        original = persistence.load(EFESStateKind.MOOD)
        with mock.patch.object(
            self.store,
            "upsert",
            side_effect=MemoryStoreError("synthetic write failure"),
        ):
            with self.assertRaises(EFESStatePersistenceError):
                persistence.save(EFESStateKind.MOOD, make_mood())
        self.assertEqual(persistence.load(EFESStateKind.MOOD), original)
        self.assertEqual(
            self.store.history(first.record_id)[-1].content,
            self.store.get(first.record_id).content,
        )

    def test_failed_initial_write_leaves_no_record(self):
        persistence = self.persistence(now=NOW)
        with mock.patch.object(
            self.store,
            "upsert",
            side_effect=MemoryStoreError("synthetic write failure"),
        ):
            with self.assertRaises(EFESStatePersistenceError):
                persistence.save(EFESStateKind.CORE_AFFECT, make_core_affect())
        self.assertEqual(self.store.record_count, 0)
        self.assertIsNone(persistence.load(EFESStateKind.CORE_AFFECT))

    def test_oversized_serialized_state_is_rejected(self):
        persistence = self.persistence(max_state_bytes=1024)
        with mock.patch(
            "hea.efes.persistence.json.dumps",
            return_value="{" + '"x":"' + "a" * 2000 + '"}',
        ):
            with self.assertRaises(EFESStatePersistenceError):
                persistence.save(EFESStateKind.CORE_AFFECT, make_core_affect())
        self.assertEqual(self.store.record_count, 0)

    def test_closed_store_fails_closed(self):
        persistence = self.persistence()
        self.store.close()
        with self.assertRaises(EFESStatePersistenceError):
            persistence.save(EFESStateKind.CORE_AFFECT, make_core_affect())
        with self.assertRaises(EFESStatePersistenceError):
            persistence.load(EFESStateKind.CORE_AFFECT)

    def test_wrong_passphrase_cannot_open_the_encrypted_store(self):
        persistence = self.persistence(now=NOW)
        persistence.save(EFESStateKind.CORE_AFFECT, make_core_affect())
        self.store.close()
        with self.assertRaises(IncorrectPassphraseError):
            EncryptedMemoryStore.open(self.db_path, "wrong-passphrase-value")


class PersistenceIntegrityTests(PersistenceFixture):
    def _record(self, kind: EFESStateKind):
        records = self.store.list_records(
            kind=MemoryKind.EPISODIC,
            query=f"{SOURCE_PREFIX}{kind.value}",
            limit=10,
        )
        return next(
            item
            for item in records
            if item.source == f"{SOURCE_PREFIX}{kind.value}"
        )

    def test_unknown_envelope_version_is_incompatible(self):
        persistence = self.persistence(now=NOW)
        persistence.save(EFESStateKind.CORE_AFFECT, make_core_affect())
        record = self._record(EFESStateKind.CORE_AFFECT)
        payload = json.loads(record.content)
        payload["schema_version"] = 2
        self.store.update(record.record_id, json.dumps(payload))
        with self.assertRaises(EFESStatePersistenceCompatibilityError):
            persistence.load(EFESStateKind.CORE_AFFECT)

    def test_unknown_state_schema_version_is_incompatible(self):
        persistence = self.persistence(now=NOW)
        persistence.save(EFESStateKind.CORE_AFFECT, make_core_affect())
        record = self._record(EFESStateKind.CORE_AFFECT)
        payload = json.loads(record.content)
        payload["state"]["schema_version"] = 2
        self.store.update(record.record_id, json.dumps(payload))
        with self.assertRaises(EFESStatePersistenceCompatibilityError):
            persistence.load(EFESStateKind.CORE_AFFECT)

    def test_incompatible_envelope_kind_is_rejected(self):
        persistence = self.persistence(now=NOW)
        persistence.save(EFESStateKind.CORE_AFFECT, make_core_affect())
        record = self._record(EFESStateKind.CORE_AFFECT)
        payload = json.loads(record.content)
        payload["kind"] = EFESStateKind.MOOD.value
        self.store.update(record.record_id, json.dumps(payload))
        with self.assertRaises(EFESStatePersistenceIntegrityError):
            persistence.load(EFESStateKind.CORE_AFFECT)

    def test_duplicate_records_for_one_kind_are_not_silently_resolved(self):
        persistence = self.persistence(now=NOW)
        persistence.save(EFESStateKind.CORE_AFFECT, make_core_affect())
        record = self._record(EFESStateKind.CORE_AFFECT)
        self.store.add(
            MemoryKind.EPISODIC,
            record.content,
            source=record.source,
            sensitivity=record.sensitivity,
            tags=record.tags,
        )
        with self.assertRaises(EFESStatePersistenceIntegrityError):
            persistence.load(EFESStateKind.CORE_AFFECT)

    def test_unparseable_envelope_is_rejected(self):
        persistence = self.persistence(now=NOW)
        persistence.save(EFESStateKind.MOOD, make_mood())
        record = self._record(EFESStateKind.MOOD)
        self.store.update(record.record_id, "not-json")
        with self.assertRaises(EFESStatePersistenceIntegrityError):
            persistence.load(EFESStateKind.MOOD)

    def test_authenticated_ciphertext_corruption_is_detected(self):
        persistence = self.persistence(now=NOW)
        persistence.save(EFESStateKind.CORE_AFFECT, make_core_affect())
        self.store.close()
        connection = sqlite3.connect(self.db_path)
        try:
            connection.execute(
                "UPDATE encrypted_records SET ciphertext = ?",
                (b"corrupted",),
            )
            connection.commit()
        finally:
            connection.close()
        self.store = EncryptedMemoryStore.open(self.db_path, PASSPHRASE)
        self.addCleanup(self.store.close)
        persistence = self.persistence(now=NOW)
        with self.assertRaises(EFESStatePersistenceIntegrityError):
            persistence.load(EFESStateKind.CORE_AFFECT)

    def test_save_refuses_to_overwrite_an_unknown_newer_envelope(self):
        persistence = self.persistence(now=NOW)
        persistence.save(EFESStateKind.CORE_AFFECT, make_core_affect())
        record = self._record(EFESStateKind.CORE_AFFECT)
        payload = json.loads(record.content)
        payload["schema_version"] = 99
        self.store.update(record.record_id, json.dumps(payload))
        with self.assertRaises(EFESStatePersistenceCompatibilityError):
            persistence.save(EFESStateKind.CORE_AFFECT, make_core_affect())
        current = self._record(EFESStateKind.CORE_AFFECT)
        self.assertEqual(json.loads(current.content)["schema_version"], 99)


class LegacyAffectMigrationTests(PersistenceFixture):
    def test_explicit_migration_copies_without_modifying_legacy_record(self):
        legacy_adapter = EncryptedMemoryAffectPersistence(self.store)
        expected = AffectEngine().snapshot
        legacy_adapter.save(expected)
        legacy_records = self.store.list_records(
            kind=MemoryKind.EPISODIC,
            query=LEGACY_AFFECT_SOURCE,
            limit=10,
        )
        legacy = [
            item for item in legacy_records
            if item.source == LEGACY_AFFECT_SOURCE
        ]
        self.assertEqual(len(legacy), 1)
        before = legacy[0].content
        persistence = self.persistence(
            kinds=(EFESStateKind.LEGACY_AFFECT,)
        )
        receipt = persistence.migrate_legacy_affect()
        self.assertIsNotNone(receipt)
        self.assertEqual(receipt.kind, EFESStateKind.LEGACY_AFFECT)
        self.assertEqual(
            self.store.get(legacy[0].record_id).content, before
        )
        migrated = persistence.load(EFESStateKind.LEGACY_AFFECT)
        self.assertIsInstance(migrated, AffectSnapshot)
        self.assertEqual(migrated, expected)

    def test_migration_requires_explicit_legacy_kind(self):
        persistence = self.persistence(kinds=(EFESStateKind.CORE_AFFECT,))
        with self.assertRaises(EFESStatePersistenceNotAllowedError):
            persistence.migrate_legacy_affect()

    def test_migration_without_legacy_state_returns_none(self):
        persistence = self.persistence(kinds=(EFESStateKind.LEGACY_AFFECT,))
        self.assertIsNone(persistence.migrate_legacy_affect())


class ProposalInboxSnapshotTests(unittest.TestCase):
    def test_snapshot_round_trip_preserves_review_metadata(self):
        inbox = populated_inbox()
        result = inbox.list_entries()[0]
        inbox.review(
            result.tendency_id,
            status=ProposalReviewStatus.ACKNOWLEDGED,
            reviewer_id="reviewer:persist",
            reviewed_at=result.submitted_at + timedelta(seconds=1),
        )
        snapshot = inbox.snapshot()
        restored = ProposalInboxSnapshot.from_dict(snapshot.to_dict())
        self.assertEqual(restored, snapshot)
        self.assertEqual(restored.entries[0].reviewer_id, "reviewer:persist")
        self.assertEqual(
            restored.entries[0].status, ProposalReviewStatus.ACKNOWLEDGED
        )
        self.assertNotIn("token", snapshot.to_dict())

    def test_restore_populates_an_empty_inbox_and_rejects_implicit_merge(self):
        source = populated_inbox()
        snapshot = source.snapshot()
        target = make_inbox()
        target.restore(snapshot)
        self.assertEqual(target.list_entries(), source.list_entries())
        with self.assertRaises(ProposalInboxError):
            target.restore(snapshot)
        with self.assertRaises(ProposalInboxError):
            target.restore(snapshot, replace=False)

    def test_restore_rejects_changed_identity_version_policy_or_capacity(self):
        snapshot = populated_inbox().snapshot()
        other_identity = ProposalInbox(
            ProposalInboxConfig(
                "inbox:other", "1", ("policy:persist",), max_pending=8
            )
        )
        with self.assertRaises(ProposalInboxError):
            other_identity.restore(snapshot)
        other_version = ProposalInbox(
            ProposalInboxConfig(
                "inbox:persist", "2", ("policy:persist",), max_pending=8
            )
        )
        with self.assertRaises(ProposalInboxError):
            other_version.restore(snapshot)
        other_policy = ProposalInbox(
            ProposalInboxConfig(
                "inbox:persist", "1", ("policy:other",), max_pending=8
            )
        )
        with self.assertRaises(ProposalInboxError):
            other_policy.restore(snapshot)
        one_pending = ProposalInbox(
            ProposalInboxConfig(
                "inbox:persist", "1", ("policy:persist",), max_pending=1
            )
        )
        one_pending.restore(snapshot)
        many = ProposalInbox(
            ProposalInboxConfig(
                "inbox:persist", "1", ("policy:persist",), max_pending=8
            )
        )
        for index, event_id in enumerate(("event:persist-two", "event:persist-three")):
            result = make_result(
                event_id=event_id,
                base=datetime.now(UTC) - timedelta(seconds=6 - index),
            )
            many.submit(
                result,
                submitted_at=result.evaluated_at + timedelta(seconds=1),
            )
        with self.assertRaises(ProposalInboxError):
            one_pending.restore(many.snapshot(), replace=True)

    def test_snapshot_cannot_contain_entry_from_another_inbox(self):
        snapshot = populated_inbox().snapshot()
        entry = replace(snapshot.entries[0], inbox_id="inbox:other")
        with self.assertRaises(ProposalInboxError):
            ProposalInboxSnapshot(config=snapshot.config, entries=(entry,))


class HostPersistenceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self._temporary.cleanup)
        self.db_path = Path(self._temporary.name) / "memory.sqlite3"
        self.store = EncryptedMemoryStore.create(
            self.db_path, PASSPHRASE, kdf=FAST_KDF
        )
        self.addCleanup(self.store.close)
        self.persistence = EFESStatePersistence(
            self.store,
            EFESStatePersistenceConfig(
                allowed_kinds=(EFESStateKind.PROPOSAL_INBOX,)
            ),
        )
        self.config = HEAConfig(
            security=SecurityConfig(
                audit_log_path=str(Path(self._temporary.name) / "audit.jsonl"),
                audit_required=False,
            )
        )

    async def test_host_restart_restores_inbox_but_not_credentials(self):
        host = Host(self.config)
        host.register_proposal_inbox(
            make_inbox(), state_persistence=self.persistence
        )
        old_credential = host.grant_efes_proposal_reviewer("reviewer:one")
        result = make_result()
        await host.start()
        receipt = await host.submit_efes_proposals(result)
        self.assertEqual(len(receipt.added_entry_ids), 1)
        await host.stop()

        restarted = Host(self.config)
        restarted.register_proposal_inbox(
            make_inbox(), state_persistence=self.persistence
        )
        await restarted.start()
        pending = restarted.list_efes_proposals(
            status=ProposalReviewStatus.PENDING
        )
        self.assertEqual(len(pending), 1)
        self.assertEqual(
            pending[0].tendency_id, result.selected[0].tendency_id
        )
        with self.assertRaises(ProposalReviewerAuthorizationError):
            await restarted.review_efes_proposal(
                pending[0].tendency_id,
                credential=old_credential,
                status=ProposalReviewStatus.ACKNOWLEDGED,
            )
        new_credential = restarted.grant_efes_proposal_reviewer("reviewer:one")
        reviewed = await restarted.review_efes_proposal(
            pending[0].tendency_id,
            credential=new_credential,
            status=ProposalReviewStatus.ACKNOWLEDGED,
        )
        self.assertEqual(reviewed.reviewer_id, "reviewer:one")
        await restarted.stop()

    async def test_restart_preserves_acknowledged_review_metadata(self):
        host = Host(self.config)
        host.register_proposal_inbox(
            make_inbox(), state_persistence=self.persistence
        )
        credential = host.grant_efes_proposal_reviewer("reviewer:one")
        result = make_result()
        await host.start()
        await host.submit_efes_proposals(result)
        await host.review_efes_proposal(
            result.selected[0].tendency_id,
            credential=credential,
            status=ProposalReviewStatus.ACKNOWLEDGED,
        )
        await host.stop()

        restarted = Host(self.config)
        restarted.register_proposal_inbox(
            make_inbox(), state_persistence=self.persistence
        )
        await restarted.start()
        acknowledged = restarted.list_efes_proposals(
            status=ProposalReviewStatus.ACKNOWLEDGED
        )
        self.assertEqual(len(acknowledged), 1)
        self.assertEqual(acknowledged[0].reviewer_id, "reviewer:one")
        self.assertFalse(hasattr(acknowledged[0], "execute"))
        await restarted.stop()

    async def test_persistence_failure_rolls_back_in_memory_review(self):
        host = Host(self.config)
        host.register_proposal_inbox(
            make_inbox(), state_persistence=self.persistence
        )
        credential = host.grant_efes_proposal_reviewer("reviewer:one")
        result = make_result()
        await host.start()
        await host.submit_efes_proposals(result)
        with mock.patch.object(
            self.persistence,
            "save",
            side_effect=EFESStatePersistenceError("synthetic disk failure"),
        ):
            with self.assertRaises(ProposalHostPersistenceError):
                await host.review_efes_proposal(
                    result.selected[0].tendency_id,
                    credential=credential,
                    status=ProposalReviewStatus.ACKNOWLEDGED,
                )
        pending = host.list_efes_proposals(
            status=ProposalReviewStatus.PENDING
        )
        self.assertEqual(len(pending), 1)
        self.assertIsNone(pending[0].reviewer_id)
        await host.stop()

    async def test_concurrent_host_submissions_persist_every_committed_entry(self):
        inbox = ProposalInbox(
            ProposalInboxConfig(
                "inbox:persist-p11",
                "1",
                ("policy:persist",),
                max_pending=64,
            )
        )
        host = Host(self.config)
        host.register_proposal_inbox(
            inbox,
            state_persistence=self.persistence,
        )
        await host.start()
        base = datetime.now(UTC) - timedelta(seconds=5)
        results = tuple(
            make_result(
                event_id=f"event:persist-p11-{index}",
                base=base + timedelta(milliseconds=index),
            )
            for index in range(32)
        )

        receipts = await asyncio.gather(
            *(host.submit_efes_proposals(result) for result in results)
        )

        self.assertEqual(
            sum(len(receipt.added_entry_ids) for receipt in receipts),
            len(results),
        )
        self.assertEqual(len(host.list_efes_proposals()), len(results))
        persisted = self.persistence.load(EFESStateKind.PROPOSAL_INBOX)
        self.assertIsInstance(persisted, ProposalInboxSnapshot)
        self.assertEqual(len(persisted.entries), len(results))
        records = tuple(
            record
            for record in self.store.list_records(
                kind=MemoryKind.EPISODIC,
                query=f"{SOURCE_PREFIX}{EFESStateKind.PROPOSAL_INBOX.value}",
                limit=10,
            )
            if record.source
            == f"{SOURCE_PREFIX}{EFESStateKind.PROPOSAL_INBOX.value}"
        )
        self.assertEqual(len(records), 1)
        history = self.store.history(records[0].record_id)
        self.assertEqual(len(history), len(results))
        self.assertEqual(
            [record.version for record in history],
            list(range(1, len(results) + 1)),
        )
        await host.stop()

    async def test_state_is_not_persisted_when_no_adapter_is_configured(self):
        host = Host(self.config)
        host.register_proposal_inbox(make_inbox())
        result = make_result()
        await host.start()
        await host.submit_efes_proposals(result)
        await host.stop()
        self.assertEqual(self.store.record_count, 0)

    async def test_persisted_inbox_contains_no_bearer_token(self):
        host = Host(self.config)
        host.register_proposal_inbox(
            make_inbox(), state_persistence=self.persistence
        )
        credential = host.grant_efes_proposal_reviewer("reviewer:one")
        result = make_result()
        await host.start()
        await host.submit_efes_proposals(result)
        await host.review_efes_proposal(
            result.selected[0].tendency_id,
            credential=credential,
            status=ProposalReviewStatus.ACKNOWLEDGED,
        )
        records = self.store.list_records(
            kind=MemoryKind.EPISODIC,
            query=f"{SOURCE_PREFIX}{EFESStateKind.PROPOSAL_INBOX.value}",
            limit=10,
        )
        self.assertEqual(len(records), 1)
        self.assertNotIn(credential.token, records[0].content)
        self.assertNotIn("token", records[0].content.casefold())
        await host.stop()

    async def test_incompatible_snapshot_prevents_host_start(self):
        host = Host(self.config)
        host.register_proposal_inbox(
            make_inbox(), state_persistence=self.persistence
        )
        await host.start()
        result = make_result()
        await host.submit_efes_proposals(result)
        await host.stop()

        different_config = ProposalInbox(
            ProposalInboxConfig(
                "inbox:persist", "2", ("policy:persist",), max_pending=8
            )
        )
        broken = Host(self.config)
        broken.register_proposal_inbox(
            different_config, state_persistence=self.persistence
        )
        with self.assertRaises(ModuleStartupError):
            await broken.start()

    async def test_runtime_accepts_persistence_only_with_a_proposal_inbox(self):
        with self.assertRaises(ValueError):
            HEARuntime(
                self.config,
                memory=self.store,
                efes_state_persistence=self.persistence,
            )
        runtime = HEARuntime(
            self.config,
            memory=self.store,
            proposal_inbox=make_inbox(),
            efes_state_persistence=self.persistence,
        )
        self.assertTrue(runtime.features.efes_state_persistence)
        self.assertTrue(
            runtime.health()["features"]["efes_state_persistence"]
        )
        await runtime.start()
        await runtime.stop()


if __name__ == "__main__":
    unittest.main()
