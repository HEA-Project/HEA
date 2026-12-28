"""Encrypted memory persistence tests using synthetic records only."""

from __future__ import annotations
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import unittest

from hea.memory import (
    EncryptedMemoryStore, IncorrectPassphraseError, KDFParameters,
    MemoryIntegrityError, MemoryKind, MemoryRecordNotFound, MemoryStoreError,
)


FAST_KDF = KDFParameters(time_cost=1, memory_cost_kib=8192, parallelism=1)
PASSPHRASE = "synthetic-unit-test-passphrase"


class MemoryStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.db_path = self.root / "private" / "memory.sqlite3"
        self.store = EncryptedMemoryStore.create(self.db_path, PASSPHRASE, kdf=FAST_KDF)

    def tearDown(self):
        if getattr(self, "store", None) is not None:
            self.store.close()
        self.temp.cleanup()

    def add_sample(self, content="synthetic memory payload"):
        return self.store.add(
            MemoryKind.EPISODIC,
            content,
            source="unit-test-fixture",
            confidence=0.9,
            importance=0.4,
            sensitivity="PRIVATE",
            tags=("fixture", "synthetic"),
        )

    def test_create_sets_owner_only_permissions(self):
        self.assertEqual(stat.S_IMODE(self.db_path.stat().st_mode), 0o600)

    def test_create_refuses_to_overwrite_existing_file(self):
        with self.assertRaises(MemoryStoreError):
            EncryptedMemoryStore.create(self.db_path, PASSPHRASE, kdf=FAST_KDF)

    def test_passphrase_must_have_minimum_length(self):
        with self.assertRaises(ValueError):
            EncryptedMemoryStore.create(self.root / "weak.db", "short", kdf=FAST_KDF)

    def test_kdf_parameters_are_bounded(self):
        with self.assertRaises(ValueError):
            KDFParameters(time_cost=0)
        with self.assertRaises(ValueError):
            KDFParameters(memory_cost_kib=1024)
        with self.assertRaises(ValueError):
            KDFParameters(parallelism=True)

    def test_wrong_passphrase_cannot_unlock_store(self):
        self.store.close()
        self.store = None
        with self.assertRaises(IncorrectPassphraseError):
            EncryptedMemoryStore.open(self.db_path, "incorrect-unit-test-passphrase")

    def test_add_and_get_record(self):
        record = self.add_sample()
        loaded = self.store.get(record.record_id)
        self.assertEqual(loaded, record)
        self.assertEqual(self.store.record_count, 1)

    def test_add_rejects_string_instead_of_tag_sequence(self):
        with self.assertRaises(ValueError):
            self.store.add(MemoryKind.EPISODIC, "content", source="unit-test", tags="not-a-sequence")
        self.assertEqual(self.store.record_count, 0)

    def test_record_payload_is_encrypted_at_rest(self):
        secret_marker = "SYNTHETIC-PLAINTEXT-CHECK-ONLY"
        self.add_sample(secret_marker)
        self.store.close()
        self.store = None
        for path in self.root.rglob("*"):
            if path.is_file():
                self.assertNotIn(secret_marker.encode(), path.read_bytes())

    def test_update_creates_new_version_and_keeps_history(self):
        first = self.add_sample("version one")
        second = self.store.update(first.record_id, "version two", importance=0.8)
        self.assertEqual(second.version, 2)
        self.assertEqual(self.store.get(first.record_id, version=1).content, "version one")
        self.assertEqual(self.store.get(first.record_id).content, "version two")
        self.assertEqual([item.version for item in self.store.history(first.record_id)], [1, 2])

    def test_update_missing_record_raises(self):
        with self.assertRaises(MemoryRecordNotFound):
            self.store.update("missing-record", "updated content")

    def test_upsert_creates_and_versions_one_stable_record(self):
        first = self.store.upsert(
            "stable-record-id",
            MemoryKind.EPISODIC,
            "first state",
            source="stable-state-fixture",
            sensitivity="PRIVATE",
            tags=("fixture",),
        )
        second = self.store.upsert(
            "stable-record-id",
            MemoryKind.EPISODIC,
            "second state",
            source="stable-state-fixture",
            sensitivity="PRIVATE",
            tags=("fixture", "updated"),
        )
        self.assertEqual(first.version, 1)
        self.assertEqual(second.version, 2)
        self.assertEqual(self.store.get("stable-record-id").content, "second state")
        self.assertEqual(
            [record.version for record in self.store.history("stable-record-id")],
            [1, 2],
        )

    def test_upsert_cannot_rebind_stable_identity(self):
        self.store.upsert(
            "stable-record-id",
            MemoryKind.EPISODIC,
            "first state",
            source="stable-state-fixture",
            sensitivity="PRIVATE",
        )
        with self.assertRaises(MemoryIntegrityError):
            self.store.upsert(
                "stable-record-id",
                MemoryKind.SEMANTIC,
                "attempted rebinding",
                source="different-source",
                sensitivity="PRIVATE",
            )
        self.assertEqual(self.store.get("stable-record-id").version, 1)

    def test_derive_record_id_is_keyed_and_stable_across_reopen(self):
        derived = self.store.derive_record_id("efes:core-affect")
        self.assertEqual(len(derived), 32)
        self.assertNotEqual(
            derived,
            self.store.derive_record_id("efes:mood"),
        )
        second_store = EncryptedMemoryStore.open(self.db_path, PASSPHRASE)
        try:
            self.assertEqual(
                second_store.derive_record_id("efes:core-affect"),
                derived,
            )
        finally:
            second_store.close()

    def test_list_filters_by_kind_and_substring(self):
        episodic = self.add_sample("robotics synthetic event")
        semantic = self.store.add(MemoryKind.SEMANTIC, "synthetic fact about text", source="unit-test", tags=("knowledge",))
        self.assertEqual(len(self.store.list_records(kind=MemoryKind.EPISODIC)), 1)
        self.assertEqual(self.store.list_records(query="ROBOTICS")[0].record_id, episodic.record_id)
        self.assertEqual(self.store.list_records(query="knowledge")[0].record_id, semantic.record_id)

    def test_list_limit_is_bounded(self):
        with self.assertRaises(ValueError):
            self.store.list_records(limit=1001)
        with self.assertRaises(ValueError):
            self.store.list_records(limit=True)

    def test_forget_removes_all_active_versions(self):
        record = self.add_sample("to be forgotten")
        self.store.update(record.record_id, "updated before forgetting")
        removed = self.store.forget(record.record_id)
        self.assertEqual(removed, 2)
        self.assertEqual(self.store.record_count, 0)
        self.assertIsNone(self.store.get(record.record_id))
        self.assertEqual(self.store.history(record.record_id), ())

    def test_backup_is_encrypted_and_can_be_reopened(self):
        record = self.add_sample("backup validation record")
        backup_path = self.root / "backup" / "memory-backup.sqlite3"
        self.store.backup(backup_path)
        self.assertEqual(stat.S_IMODE(backup_path.stat().st_mode), 0o600)
        with EncryptedMemoryStore.open(backup_path, PASSPHRASE) as backup:
            self.assertEqual(backup.get(record.record_id).content, record.content)

    def test_backup_refuses_to_overwrite(self):
        backup_path = self.root / "existing-backup.sqlite3"
        backup_path.write_bytes(b"do-not-overwrite")
        with self.assertRaises(MemoryStoreError):
            self.store.backup(backup_path)
        self.assertEqual(backup_path.read_bytes(), b"do-not-overwrite")

    def test_ciphertext_tampering_is_detected(self):
        record = self.add_sample("tamper test record")
        self.store.close()
        self.store = None
        connection = sqlite3.connect(self.db_path)
        row = connection.execute("SELECT ciphertext FROM encrypted_records WHERE record_id=?", (record.record_id,)).fetchone()
        altered = bytearray(row[0])
        altered[-1] ^= 0x01
        connection.execute("UPDATE encrypted_records SET ciphertext=? WHERE record_id=?", (bytes(altered), record.record_id))
        connection.commit()
        connection.close()
        self.store = EncryptedMemoryStore.open(self.db_path, PASSPHRASE)
        with self.assertRaises(MemoryIntegrityError):
            self.store.get(record.record_id)

    def test_nonce_registry_has_no_duplicates(self):
        for index in range(8):
            self.add_sample(f"nonce record {index}")
        total, distinct = self.store._connection.execute(
            "SELECT COUNT(*), COUNT(DISTINCT nonce) FROM nonce_registry"
        ).fetchone()
        self.assertEqual(total, distinct)

    def test_symlink_database_is_rejected(self):
        link = self.root / "link.sqlite3"
        link.symlink_to(self.db_path)
        with self.assertRaises(MemoryStoreError):
            EncryptedMemoryStore.open(link, PASSPHRASE)

    def test_create_rejects_group_or_world_writable_parent(self):
        shared = self.root / "shared"
        shared.mkdir()
        shared.chmod(0o777)
        with self.assertRaises(MemoryStoreError):
            EncryptedMemoryStore.create(shared / "memory.sqlite3", PASSPHRASE, kdf=FAST_KDF)

    def test_open_rejects_group_or_world_writable_parent(self):
        self.db_path.parent.chmod(0o777)
        with self.assertRaises(MemoryStoreError):
            EncryptedMemoryStore.open(self.db_path, PASSPHRASE)

    def test_close_zeroes_working_key_buffer_and_blocks_access(self):
        key_ref = self.store._key
        self.store.close()
        self.assertTrue(all(byte == 0 for byte in key_ref))
        with self.assertRaises(MemoryStoreError):
            _ = self.store.record_count
        self.store = None

    def test_new_store_reopens_existing_database(self):
        record = self.add_sample()
        self.store.close()
        self.store = EncryptedMemoryStore.open(self.db_path, PASSPHRASE)
        self.assertEqual(self.store.get(record.record_id).content, record.content)

    def test_update_rejects_a_string_instead_of_tag_sequence(self):
        record = self.add_sample()
        with self.assertRaises(ValueError):
            self.store.update(record.record_id, "updated", tags="not-a-sequence")
        self.assertEqual(self.store.get(record.record_id).version, 1)

    def test_unsupported_sqlite_schema_is_rejected(self):
        self.store.close()
        self.store = None
        connection = sqlite3.connect(self.db_path)
        connection.execute("PRAGMA user_version=99")
        connection.commit()
        connection.close()
        with self.assertRaises(MemoryStoreError):
            EncryptedMemoryStore.open(self.db_path, PASSPHRASE)

    def test_missing_required_table_is_rejected(self):
        self.store.close()
        self.store = None
        connection = sqlite3.connect(self.db_path)
        connection.execute("DROP TABLE encrypted_records")
        connection.commit()
        connection.close()
        with self.assertRaises(MemoryStoreError):
            EncryptedMemoryStore.open(self.db_path, PASSPHRASE)

    def test_non_sqlite_file_is_rejected(self):
        bad_path = self.root / "not-a-database.sqlite3"
        bad_path.write_text("not sqlite", encoding="utf-8")
        with self.assertRaises(MemoryStoreError):
            EncryptedMemoryStore.open(bad_path, PASSPHRASE)

    def test_rejecting_other_sqlite_database_does_not_change_journal_mode(self):
        other_path = self.root / "other.sqlite3"
        connection = sqlite3.connect(other_path)
        connection.execute("PRAGMA journal_mode=DELETE")
        connection.execute("CREATE TABLE unrelated(value TEXT)")
        connection.commit()
        connection.close()
        with self.assertRaises(MemoryStoreError):
            EncryptedMemoryStore.open(other_path, PASSPHRASE)
        connection = sqlite3.connect(other_path)
        mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
        connection.close()
        self.assertEqual(str(mode).lower(), "delete")


if __name__ == "__main__":
    unittest.main()
