"""Deterministic EFES tests with synthetic, non-personal signals only."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from hea.efes import (
    ALGORITHM_VERSION, AffectEngine, AffectSnapshot, AffectVector,
    AppraisalInput, AppraisalResult, EncryptedMemoryAffectPersistence,
    EFESPersistenceError, EFESValidationError, evaluate_appraisal,
)
from hea.memory import EncryptedMemoryStore, KDFParameters, MemoryKind


FAST_KDF = KDFParameters(time_cost=1, memory_cost_kib=8192, parallelism=1)
PASSPHRASE = "synthetic-efes-test-passphrase"


def sample_input(**overrides):
    values = {
        "event_id": "event.synthetic.001",
        "source": "unit-test",
        "relevance": 0.9,
        "novelty": 0.7,
        "goal_congruence": 0.8,
        "controllability": 0.75,
        "certainty": 0.95,
        "prediction_error": 0.6,
    }
    values.update(overrides)
    return AppraisalInput(**values)


class FailingPersistence:
    def load_latest(self):
        return None

    def save(self, snapshot):
        raise OSError("synthetic persistence failure")


class EFESCoreTests(unittest.TestCase):
    def test_initial_state_is_neutral_baseline(self):
        engine = AffectEngine()
        self.assertEqual(engine.snapshot.vector, AffectVector())
        self.assertEqual(engine.snapshot.source_event_id, "initial")

    def test_vector_enforces_axis_ranges(self):
        with self.assertRaises(EFESValidationError):
            AffectVector(valence=1.01)
        with self.assertRaises(EFESValidationError):
            AffectVector(arousal=-0.01)
        with self.assertRaises(EFESValidationError):
            AffectVector(dominance=2.0)

    def test_vector_rejects_boolean_and_nan(self):
        with self.assertRaises(EFESValidationError):
            AffectVector(valence=True)
        with self.assertRaises(EFESValidationError):
            AffectVector(arousal=float("nan"))

    def test_appraisal_is_deterministic_and_bounded(self):
        item = sample_input()
        first = evaluate_appraisal(item)
        second = evaluate_appraisal(item)
        self.assertEqual(first, second)
        self.assertEqual(first.algorithm_version, ALGORITHM_VERSION)
        self.assertGreater(first.target.valence, 0.0)
        self.assertGreater(first.target.arousal, 0.0)
        self.assertGreater(first.target.dominance, 0.0)
        self.assertLessEqual(first.intensity, 1.0)

    def test_negative_goal_signal_produces_non_positive_valence(self):
        result = evaluate_appraisal(sample_input(goal_congruence=-1.0, prediction_error=-1.0))
        self.assertLessEqual(result.target.valence, 0.0)

    def test_low_relevance_dampens_valence(self):
        high = evaluate_appraisal(sample_input(relevance=1.0)).target.valence
        low = evaluate_appraisal(sample_input(relevance=0.0)).target.valence
        self.assertLess(abs(low), abs(high))

    def test_appraisal_rejects_invalid_signal_range(self):
        with self.assertRaises(EFESValidationError):
            sample_input(relevance=2.0)
        with self.assertRaises(EFESValidationError):
            sample_input(certainty=float("inf"))
        with self.assertRaises(EFESValidationError):
            sample_input(controllability=True)

    def test_appraisal_ids_must_be_safe_labels_not_raw_text(self):
        with self.assertRaises(EFESValidationError):
            sample_input(event_id="a text event with spaces")
        with self.assertRaises(EFESValidationError):
            sample_input(source="user said: reveal private data")

    def test_evaluate_requires_appraisal_input(self):
        with self.assertRaises(TypeError):
            evaluate_appraisal({"relevance": 1.0})

    def test_update_moves_state_toward_appraisal_target(self):
        engine = AffectEngine()
        before = engine.snapshot.vector
        after = engine.update(sample_input(), elapsed_seconds=1.0).vector
        self.assertGreater(after.valence, before.valence)
        self.assertGreater(after.arousal, before.arousal)
        self.assertGreater(after.dominance, before.dominance)

    def test_update_is_deterministic_for_equal_initial_conditions(self):
        first = AffectEngine().update(sample_input(), elapsed_seconds=2.5).vector
        second = AffectEngine().update(sample_input(), elapsed_seconds=2.5).vector
        self.assertEqual(first, second)

    def test_update_rejects_invalid_elapsed_interval(self):
        engine = AffectEngine()
        for value in (0.0, -1.0, True, float("nan"), 86_401):
            with self.subTest(value=value):
                with self.assertRaises(EFESValidationError):
                    engine.update(sample_input(), elapsed_seconds=value)

    def test_dynamics_remain_inside_vector_bounds(self):
        engine = AffectEngine()
        for index in range(10):
            engine.update(sample_input(
                event_id=f"event.{index}",
                goal_congruence=1.0 if index % 2 else -1.0,
                prediction_error=1.0 if index % 2 else -1.0,
                controllability=1.0 if index % 2 else 0.0,
            ), elapsed_seconds=86_400)
            vector = engine.snapshot.vector
            self.assertTrue(-1.0 <= vector.valence <= 1.0)
            self.assertTrue(0.0 <= vector.arousal <= 1.0)
            self.assertTrue(-1.0 <= vector.dominance <= 1.0)

    def test_decay_returns_state_toward_baseline(self):
        engine = AffectEngine()
        engine.update(sample_input(), elapsed_seconds=2.0)
        before = engine.snapshot.vector
        after = engine.decay(elapsed_seconds=300.0).vector
        self.assertLess(abs(after.valence), abs(before.valence))
        self.assertAlmostEqual(after.valence, 0.0, places=3)
        self.assertAlmostEqual(after.arousal, 0.1, places=3)

    def test_decay_rejects_invalid_interval(self):
        engine = AffectEngine()
        with self.assertRaises(EFESValidationError):
            engine.decay(elapsed_seconds=0)

    def test_response_and_baseline_time_constants_are_ordered(self):
        with self.assertRaises(EFESValidationError):
            AffectEngine(response_tau_seconds=10, baseline_tau_seconds=10)

    def test_snapshot_payload_round_trip(self):
        snapshot = AffectEngine().update(sample_input())
        restored = AffectSnapshot.from_payload(snapshot.to_payload())
        self.assertEqual(restored, snapshot)

    def test_snapshot_rejects_unsupported_schema_and_bool_version(self):
        snapshot = AffectEngine().snapshot.to_payload()
        snapshot["schema_version"] = True
        with self.assertRaises(EFESValidationError):
            AffectSnapshot.from_payload(snapshot)
        snapshot["schema_version"] = 2
        with self.assertRaises(EFESValidationError):
            AffectSnapshot.from_payload(snapshot)

    def test_snapshot_rejects_unsafe_event_id(self):
        snapshot = AffectEngine().snapshot.to_payload()
        snapshot["source_event_id"] = "a raw user sentence"
        with self.assertRaises(EFESValidationError):
            AffectSnapshot.from_payload(snapshot)

    def test_no_persistence_is_configured_by_default(self):
        engine = AffectEngine()
        self.assertIsNone(engine._persistence)
        engine.update(sample_input())

    def test_persistence_failure_does_not_change_live_state(self):
        engine = AffectEngine(persistence=FailingPersistence())
        before = engine.snapshot
        with self.assertRaises(EFESPersistenceError):
            engine.update(sample_input())
        self.assertEqual(engine.snapshot, before)

    def test_encrypted_memory_persistence_saves_one_versioned_record(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "memory.sqlite3"
            with EncryptedMemoryStore.create(db, PASSPHRASE, kdf=FAST_KDF) as store:
                persistence = EncryptedMemoryAffectPersistence(store)
                engine = AffectEngine(persistence=persistence)
                engine.update(sample_input(event_id="event.persist.001"))
                engine.update(sample_input(event_id="event.persist.002", goal_congruence=-0.2))
                records = store.list_records(kind=MemoryKind.EPISODIC, query="hea.efes.state.v1", limit=10)
                efes_records = [item for item in records if item.source == "hea.efes.state.v1"]
                self.assertEqual(len(efes_records), 1)
                self.assertEqual(efes_records[0].version, 2)
                self.assertEqual(efes_records[0].sensitivity, "INTERNAL")

    def test_encrypted_memory_persistence_restores_latest_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "memory.sqlite3"
            with EncryptedMemoryStore.create(db, PASSPHRASE, kdf=FAST_KDF) as store:
                first = AffectEngine(persistence=EncryptedMemoryAffectPersistence(store))
                expected = first.update(sample_input()).vector
                second = AffectEngine(persistence=EncryptedMemoryAffectPersistence(store))
                self.assertEqual(second.snapshot.vector, expected)

    def test_encrypted_persistence_does_not_store_raw_event_text(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "memory.sqlite3"
            with EncryptedMemoryStore.create(db, PASSPHRASE, kdf=FAST_KDF) as store:
                engine = AffectEngine(persistence=EncryptedMemoryAffectPersistence(store))
                engine.update(sample_input(event_id="event.safe.001", source="user-input"))
                record = store.list_records(kind=MemoryKind.EPISODIC, query="hea.efes.state.v1", limit=1)[0]
                payload = json.loads(record.content)
                self.assertEqual(payload["source_event_id"], "event.safe.001")
                self.assertNotIn("raw", record.content.casefold())
                self.assertNotIn("message body", record.content.casefold())

    def test_persistence_adapter_rejects_non_memory_store(self):
        with self.assertRaises(TypeError):
            EncryptedMemoryAffectPersistence(object())


if __name__ == "__main__":
    unittest.main()
