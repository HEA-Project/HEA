"""P11 concurrency regressions using synthetic EFES data only."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
import tempfile
from threading import Barrier
import unittest

from hea.efes import (
    AffectEngine,
    EFESStateKind,
    EFESStatePersistence,
    EFESStatePersistenceConfig,
    ProposalInbox,
    ProposalInboxError,
    ProposalReviewStatus,
)
from hea.memory import EncryptedMemoryStore, KDFParameters, MemoryKind
from tests.test_efes import PASSPHRASE, sample_input
from tests.test_efes_persistence import NOW
from tests.test_efes_proposals import inbox, make_arbitration_result


FAST_KDF = KDFParameters(time_cost=1, memory_cost_kib=8192, parallelism=1)


def unique_result(index: int):
    original = make_arbitration_result()
    tendency = replace(
        original.selected[0],
        tendency_id=f"tendency:p11-{index}",
    )
    return replace(original, selected=(tendency,))


class ProposalInboxConcurrencyTests(unittest.TestCase):
    def test_concurrent_duplicate_submission_is_linearizable(self):
        workers = 32
        target = inbox(max_pending=workers)
        result = make_arbitration_result()
        barrier = Barrier(workers)

        def submit(_):
            barrier.wait(timeout=10)
            return target.submit(
                result,
                submitted_at=NOW + timedelta(seconds=3),
            )

        with ThreadPoolExecutor(max_workers=workers) as pool:
            receipts = tuple(pool.map(submit, range(workers)))

        self.assertEqual(
            sum(len(receipt.added_entry_ids) for receipt in receipts),
            1,
        )
        self.assertEqual(
            sum(len(receipt.duplicate_tendency_ids) for receipt in receipts),
            workers - 1,
        )
        self.assertEqual(len(target.list_pending()), 1)

    def test_capacity_is_never_exceeded_by_racing_unique_submissions(self):
        workers = 24
        capacity = 12
        target = inbox(max_pending=capacity)
        results = tuple(unique_result(index) for index in range(workers))
        barrier = Barrier(workers)

        def submit(result):
            barrier.wait(timeout=10)
            try:
                return target.submit(
                    result,
                    submitted_at=NOW + timedelta(seconds=3),
                )
            except ProposalInboxError:
                return None

        with ThreadPoolExecutor(max_workers=workers) as pool:
            outcomes = tuple(pool.map(submit, results))

        accepted = tuple(item for item in outcomes if item is not None)
        rejected = tuple(item for item in outcomes if item is None)
        self.assertEqual(len(accepted), capacity)
        self.assertEqual(len(rejected), workers - capacity)
        self.assertEqual(len(target.list_pending()), capacity)
        self.assertLessEqual(len(target.snapshot().entries), capacity)

    def test_only_one_concurrent_reviewer_can_transition_an_entry(self):
        workers = 24
        target = inbox(max_pending=workers)
        result = make_arbitration_result()
        target.submit(result, submitted_at=NOW + timedelta(seconds=3))
        tendency_id = result.selected[0].tendency_id
        barrier = Barrier(workers)

        def review(index):
            barrier.wait(timeout=10)
            status = (
                ProposalReviewStatus.ACKNOWLEDGED
                if index % 2 == 0
                else ProposalReviewStatus.DISMISSED
            )
            try:
                return target.review(
                    tendency_id,
                    status=status,
                    reviewer_id=f"reviewer:p11-{index}",
                    reviewed_at=NOW + timedelta(seconds=4),
                )
            except ProposalInboxError:
                return None

        with ThreadPoolExecutor(max_workers=workers) as pool:
            outcomes = tuple(pool.map(review, range(workers)))

        accepted = tuple(item for item in outcomes if item is not None)
        rejected = tuple(item for item in outcomes if item is None)
        self.assertEqual(len(accepted), 1)
        self.assertEqual(len(rejected), workers - 1)
        self.assertIn(
            target.get(tendency_id).status,
            {
                ProposalReviewStatus.ACKNOWLEDGED,
                ProposalReviewStatus.DISMISSED,
            },
        )

    def test_concurrent_readers_observe_valid_snapshots_while_writers_submit(self):
        writers = 16
        target = inbox(max_pending=writers)
        results = tuple(unique_result(index) for index in range(writers))
        barrier = Barrier(writers + 4)

        def writer(result):
            barrier.wait(timeout=10)
            return target.submit(
                result,
                submitted_at=NOW + timedelta(seconds=3),
            )

        def reader(_):
            barrier.wait(timeout=10)
            snapshots = []
            for _ in range(40):
                snapshot = target.snapshot()
                ids = [entry.tendency_id for entry in snapshot.entries]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertLessEqual(
                    sum(
                        entry.status is ProposalReviewStatus.PENDING
                        for entry in snapshot.entries
                    ),
                    target.config.max_pending,
                )
                snapshots.append(len(snapshot.entries))
            return snapshots

        with ThreadPoolExecutor(max_workers=writers + 4) as pool:
            write_futures = [pool.submit(writer, item) for item in results]
            read_futures = [pool.submit(reader, index) for index in range(4)]
            for future in write_futures:
                future.result(timeout=15)
            for future in read_futures:
                future.result(timeout=15)

        self.assertEqual(len(target.list_pending()), writers)


class AffectConcurrencyTests(unittest.TestCase):
    def test_shared_affect_engine_serializes_concurrent_updates(self):
        workers = 32
        engine = AffectEngine()
        barrier = Barrier(workers)

        def update(index):
            barrier.wait(timeout=10)
            return engine.update(
                sample_input(event_id=f"event:p11.{index}"),
                elapsed_seconds=0.5,
            )

        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = tuple(pool.map(update, range(workers)))

        self.assertEqual(len(results), workers)
        self.assertIn(
            engine.snapshot.source_event_id,
            {item.source_event_id for item in results},
        )
        vector = engine.snapshot.vector
        self.assertTrue(-1.0 <= vector.valence <= 1.0)
        self.assertTrue(0.0 <= vector.arousal <= 1.0)
        self.assertTrue(-1.0 <= vector.dominance <= 1.0)

    def test_independent_legacy_persistence_adapters_share_one_history(self):
        workers = 24
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "memory.sqlite3"
            first_store = EncryptedMemoryStore.create(
                database, PASSPHRASE, kdf=FAST_KDF
            )
            second_store = EncryptedMemoryStore.open(database, PASSPHRASE)
            self.addCleanup(first_store.close)
            self.addCleanup(second_store.close)

            from hea.efes import EncryptedMemoryAffectPersistence

            adapters = (
                EncryptedMemoryAffectPersistence(first_store),
                EncryptedMemoryAffectPersistence(second_store),
            )
            state = AffectEngine().snapshot
            barrier = Barrier(workers)

            def save(index):
                barrier.wait(timeout=10)
                adapters[index % 2].save(state)

            with ThreadPoolExecutor(max_workers=workers) as pool:
                tuple(pool.map(save, range(workers)))

            records = tuple(
                record
                for record in first_store.list_records(
                    kind=MemoryKind.EPISODIC,
                    query="hea.efes.state.v1",
                    limit=100,
                )
                if record.source == "hea.efes.state.v1"
                and record.sensitivity == "INTERNAL"
            )
            self.assertEqual(len(records), 1)
            self.assertEqual(len(first_store.history(records[0].record_id)), workers)


class EFESStatePersistenceConcurrencyTests(unittest.TestCase):
    def test_independent_p10_adapters_preserve_all_concurrent_versions(self):
        workers = 32
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "memory.sqlite3"
            first_store = EncryptedMemoryStore.create(
                database, PASSPHRASE, kdf=FAST_KDF
            )
            second_store = EncryptedMemoryStore.open(database, PASSPHRASE)
            self.addCleanup(first_store.close)
            self.addCleanup(second_store.close)
            config = EFESStatePersistenceConfig(
                allowed_kinds=(EFESStateKind.LEGACY_AFFECT,)
            )
            adapters = (
                EFESStatePersistence(first_store, config),
                EFESStatePersistence(second_store, config),
            )
            state = AffectEngine().snapshot
            barrier = Barrier(workers)

            def save(index):
                barrier.wait(timeout=10)
                return adapters[index % 2].save(
                    EFESStateKind.LEGACY_AFFECT,
                    state,
                )

            with ThreadPoolExecutor(max_workers=workers) as pool:
                receipts = tuple(pool.map(save, range(workers)))

            record_ids = {receipt.record_id for receipt in receipts}
            self.assertEqual(len(record_ids), 1)
            history = first_store.history(next(iter(record_ids)))
            self.assertEqual(len(history), workers)
            self.assertEqual(
                [record.version for record in history],
                list(range(1, workers + 1)),
            )


if __name__ == "__main__":
    unittest.main()
