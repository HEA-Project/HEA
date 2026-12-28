"""Encrypted, versioned SQLite memory store.

All record payload fields are AES-256-GCM encrypted. The database stores only
opaque record IDs, version numbers, nonces and ciphertext outside the metadata
needed to derive and verify the encryption key.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import Enum
import hmac
import json
import math
import os
from pathlib import Path
import sqlite3
import stat
import threading
from typing import Any, Iterable
from uuid import UUID, uuid4

from argon2.low_level import Type, hash_secret_raw
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


_APPLICATION_ID = 0x48454131  # ASCII "HEA1"
_SCHEMA_VERSION = 1
_RECORD_LIMIT_BYTES = 1_048_576
_NONCE_BYTES = 12
_SALT_BYTES = 16
_KEY_BYTES = 32
_KEY_CHECK = b"HEA encrypted memory key check v1"


class MemoryStoreError(RuntimeError):
    """Base class for encrypted-memory failures."""


class MemoryFormatError(MemoryStoreError):
    """Raised for an unsupported or malformed memory database."""


class IncorrectPassphraseError(MemoryStoreError):
    """Raised when the supplied passphrase cannot unlock the store."""


class MemoryIntegrityError(MemoryStoreError):
    """Raised when authenticated ciphertext or record metadata is invalid."""


class MemoryRecordNotFound(MemoryStoreError):
    """Raised when an update targets a missing record."""


class MemoryKind(str, Enum):
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    PROCEDURAL = "procedural"
    AUTOBIOGRAPHICAL = "autobiographical"


@dataclass(frozen=True, slots=True)
class KDFParameters:
    """Argon2id parameters stored with the database.

    Defaults are a moderate local starting point, not a universal optimum.
    Benchmark on the target computer before changing them.
    """

    time_cost: int = 3
    memory_cost_kib: int = 65_536
    parallelism: int = 1

    def __post_init__(self) -> None:
        if isinstance(self.time_cost, bool) or not isinstance(self.time_cost, int) or not 1 <= self.time_cost <= 10:
            raise ValueError("Argon2id time_cost must be an integer from 1 to 10")
        if isinstance(self.memory_cost_kib, bool) or not isinstance(self.memory_cost_kib, int) or not 8_192 <= self.memory_cost_kib <= 262_144:
            raise ValueError("Argon2id memory_cost_kib must be from 8192 to 262144")
        if isinstance(self.parallelism, bool) or not isinstance(self.parallelism, int) or not 1 <= self.parallelism <= 4:
            raise ValueError("Argon2id parallelism must be an integer from 1 to 4")

    def to_json(self) -> str:
        return json.dumps({
            "time_cost": self.time_cost,
            "memory_cost_kib": self.memory_cost_kib,
            "parallelism": self.parallelism,
        }, sort_keys=True, separators=(",", ":"))

    @classmethod
    def from_json(cls, value: str) -> "KDFParameters":
        if not isinstance(value, str) or len(value) > 1024:
            raise MemoryFormatError("Database contains invalid Argon2id parameters")
        try:
            data = json.loads(value)
            if not isinstance(data, dict) or set(data) != {"time_cost", "memory_cost_kib", "parallelism"}:
                raise ValueError("invalid KDF parameter fields")
            return cls(**data)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise MemoryFormatError("Database contains invalid Argon2id parameters") from exc


@dataclass(frozen=True, slots=True)
class MemoryRecord:
    record_id: str
    kind: MemoryKind
    content: str
    source: str
    created_at: str
    confidence: float = 1.0
    importance: float = 0.5
    sensitivity: str = "PRIVATE"
    tags: tuple[str, ...] = ()
    version: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.record_id, str) or not self.record_id or len(self.record_id) > 64:
            raise ValueError("record_id must be a non-empty string of at most 64 characters")
        if not isinstance(self.kind, MemoryKind):
            raise ValueError("kind must be a MemoryKind")
        if not isinstance(self.content, str) or not self.content.strip():
            raise ValueError("content must be a non-empty string")
        if len(self.content.encode("utf-8")) > _RECORD_LIMIT_BYTES:
            raise ValueError("content exceeds the 1 MiB record limit")
        if not isinstance(self.source, str) or not self.source.strip() or len(self.source) > 512:
            raise ValueError("source must be a non-empty string of at most 512 characters")
        try:
            parsed = datetime.fromisoformat(self.created_at)
        except (TypeError, ValueError) as exc:
            raise ValueError("created_at must be an ISO-8601 timestamp") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("created_at must include a timezone")
        for name in ("confidence", "importance"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0.0 <= value <= 1.0:
                raise ValueError(f"{name} must be a finite number from 0 to 1")
        if not isinstance(self.sensitivity, str) or self.sensitivity not in {"PUBLIC", "INTERNAL", "PRIVATE", "SECRET"}:
            raise ValueError("sensitivity must be PUBLIC, INTERNAL, PRIVATE or SECRET")
        if not isinstance(self.tags, tuple) or len(self.tags) > 32:
            raise ValueError("tags must be a tuple with at most 32 entries")
        if any(not isinstance(tag, str) or not tag.strip() or len(tag) > 64 for tag in self.tags):
            raise ValueError("each tag must be a non-empty string of at most 64 characters")
        if isinstance(self.version, bool) or not isinstance(self.version, int) or self.version < 1:
            raise ValueError("version must be a positive integer")

    def to_payload(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "kind": self.kind.value,
            "content": self.content,
            "source": self.source,
            "created_at": self.created_at,
            "confidence": self.confidence,
            "importance": self.importance,
            "sensitivity": self.sensitivity,
            "tags": list(self.tags),
            "version": self.version,
        }

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "MemoryRecord":
        expected_fields = {
            "record_id", "kind", "content", "source", "created_at", "confidence",
            "importance", "sensitivity", "tags", "version",
        }
        if set(payload) != expected_fields or not isinstance(payload.get("tags"), list):
            raise MemoryIntegrityError("Decrypted memory record has an invalid field set")
        try:
            return cls(
                record_id=payload["record_id"],
                kind=MemoryKind(payload["kind"]),
                content=payload["content"],
                source=payload["source"],
                created_at=payload["created_at"],
                confidence=payload["confidence"],
                importance=payload["importance"],
                sensitivity=payload["sensitivity"],
                tags=tuple(payload["tags"]),
                version=payload["version"],
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise MemoryIntegrityError("Decrypted memory record failed validation") from exc


class EncryptedMemoryStore:
    """AES-256-GCM SQLite store with Argon2id-derived keys and record history."""

    def __init__(self, path: Path, connection: sqlite3.Connection, key: bytes, db_id: str) -> None:
        self.path = path
        self._connection = connection
        self._key = bytearray(key)
        self._db_id = db_id
        self._lock = threading.RLock()
        self._closed = False

    def derive_record_id(self, purpose: str) -> str:
        """Derive an opaque, stable record ID scoped to this encrypted store.

        The identifier is keyed with the unlocked database key. This lets
        cooperating adapters address the same logical record without exposing
        the record's purpose in SQLite's plaintext record index.
        """
        self._ensure_open()
        if not isinstance(purpose, str) or not purpose or len(purpose) > 256:
            raise ValueError("purpose must be a non-empty string of at most 256 characters")
        context = b"HEA-MEMORY-STABLE-ID:v1:" + purpose.encode("utf-8")
        return hmac.new(bytes(self._key), context, "sha256").hexdigest()[:32]

    @staticmethod
    def _validate_passphrase(passphrase: str) -> bytes:
        if not isinstance(passphrase, str) or len(passphrase) < 12:
            raise ValueError("passphrase must contain at least 12 characters")
        encoded = passphrase.encode("utf-8")
        if len(encoded) > 4096:
            raise ValueError("passphrase is too long")
        return encoded

    @staticmethod
    def _derive_key(passphrase: bytes, salt: bytes, params: KDFParameters) -> bytes:
        return hash_secret_raw(
            secret=passphrase,
            salt=salt,
            time_cost=params.time_cost,
            memory_cost=params.memory_cost_kib,
            parallelism=params.parallelism,
            hash_len=_KEY_BYTES,
            type=Type.ID,
            version=19,
        )

    @staticmethod
    def _validated_parent(path: Path, *, create: bool) -> Path:
        try:
            if create:
                path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            parent = path.parent.resolve(strict=True)
            metadata = parent.stat()
        except (OSError, RuntimeError, ValueError) as exc:
            raise MemoryStoreError("Memory database parent directory is unavailable") from exc
        if not stat.S_ISDIR(metadata.st_mode):
            raise MemoryStoreError("Memory database parent must be a directory")
        if metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise MemoryStoreError(
                "Memory database parent must not be group-writable or world-writable"
            )
        return parent

    @staticmethod
    def _prepare_new_path(path: str | Path) -> Path:
        requested = Path(path).expanduser().absolute()
        parent = EncryptedMemoryStore._validated_parent(requested, create=True)
        if not requested.name:
            raise MemoryStoreError("Memory database path must name a file")
        target = parent / requested.name
        flags = os.O_CREAT | os.O_EXCL | os.O_RDWR
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        elif target.is_symlink():
            raise MemoryStoreError("Refusing to create a memory database through a symlink")
        try:
            descriptor = os.open(target, flags, 0o600)
        except FileExistsError as exc:
            raise MemoryStoreError(f"Memory database already exists: {target}") from exc
        except OSError as exc:
            raise MemoryStoreError("Could not safely create the memory database file") from exc
        try:
            metadata = os.fstat(descriptor)
            if not stat.S_ISREG(metadata.st_mode):
                raise MemoryStoreError("Memory database must be a regular file")
            os.fchmod(descriptor, 0o600)
        finally:
            os.close(descriptor)
        return target

    @staticmethod
    def _prepare_existing_path(path: str | Path) -> Path:
        requested = Path(path).expanduser().absolute()
        parent = EncryptedMemoryStore._validated_parent(requested, create=False)
        target = parent / requested.name
        flags = os.O_RDONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        elif target.is_symlink():
            raise MemoryStoreError("Memory database must not be a symbolic link")
        try:
            descriptor = os.open(target, flags)
        except OSError as exc:
            raise MemoryStoreError("Memory database must be an accessible regular file") from exc
        try:
            metadata = os.fstat(descriptor)
            if not stat.S_ISREG(metadata.st_mode):
                raise MemoryStoreError("Memory database must be an existing regular file")
            os.fchmod(descriptor, 0o600)
        finally:
            os.close(descriptor)
        return target

    @staticmethod
    def _connect(path: Path, *, enable_wal: bool = True) -> sqlite3.Connection:
        try:
            connection = sqlite3.connect(path, timeout=5.0, isolation_level=None, check_same_thread=False)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys=ON")
            if enable_wal:
                journal_mode = connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
                if str(journal_mode).lower() != "wal":
                    raise MemoryFormatError("SQLite could not enable WAL mode")
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("PRAGMA secure_delete=ON")
            connection.execute("PRAGMA trusted_schema=OFF")
            connection.execute("PRAGMA temp_store=MEMORY")
            connection.execute("PRAGMA busy_timeout=5000")
            return connection
        except sqlite3.Error as exc:
            raise MemoryFormatError("Could not open the SQLite memory database") from exc

    @classmethod
    def create(
        cls,
        path: str | Path,
        passphrase: str,
        *,
        kdf: KDFParameters | None = None,
    ) -> "EncryptedMemoryStore":
        passphrase_bytes = cls._validate_passphrase(passphrase)
        params = kdf or KDFParameters()
        if not isinstance(params, KDFParameters):
            raise TypeError("kdf must be a KDFParameters object")
        target = cls._prepare_new_path(path)
        connection = None
        try:
            salt = os.urandom(_SALT_BYTES)
            db_id = str(uuid4())
            key = cls._derive_key(passphrase_bytes, salt, params)
            connection = cls._connect(target)
            connection.execute(f"PRAGMA application_id={_APPLICATION_ID}")
            connection.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")
            connection.executescript("""
                CREATE TABLE metadata (
                    key TEXT PRIMARY KEY NOT NULL,
                    value BLOB NOT NULL
                );
                CREATE TABLE nonce_registry (
                    nonce BLOB PRIMARY KEY NOT NULL CHECK(length(nonce) = 12)
                );
                CREATE TABLE encrypted_records (
                    record_id TEXT NOT NULL,
                    version INTEGER NOT NULL CHECK(version >= 1),
                    nonce BLOB NOT NULL UNIQUE,
                    ciphertext BLOB NOT NULL,
                    PRIMARY KEY(record_id, version),
                    FOREIGN KEY(nonce) REFERENCES nonce_registry(nonce)
                );
            """)
            nonce = os.urandom(_NONCE_BYTES)
            connection.execute("INSERT INTO nonce_registry(nonce) VALUES (?)", (nonce,))
            aad = f"HEA-MEMORY-KEY-CHECK:v1:{db_id}".encode("utf-8")
            check_ciphertext = AESGCM(key).encrypt(nonce, _KEY_CHECK, aad)
            metadata = {
                "db_id": db_id,
                "schema_version": str(_SCHEMA_VERSION),
                "kdf": "argon2id",
                "kdf_parameters": params.to_json(),
                "salt": salt.hex(),
                "key_check_nonce": nonce.hex(),
                "key_check_ciphertext": check_ciphertext.hex(),
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            connection.executemany(
                "INSERT INTO metadata(key, value) VALUES (?, ?)",
                [(name, value.encode("utf-8")) for name, value in metadata.items()],
            )
            connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            cls._secure_sidecars(target)
            return cls(target, connection, key, db_id)
        except Exception:
            if connection is not None:
                connection.close()
            for suffix in ("", "-wal", "-shm"):
                try:
                    Path(str(target) + suffix).unlink(missing_ok=True)
                except OSError:
                    pass
            raise

    @classmethod
    def open(cls, path: str | Path, passphrase: str) -> "EncryptedMemoryStore":
        passphrase_bytes = cls._validate_passphrase(passphrase)
        target = cls._prepare_existing_path(path)
        connection = cls._connect(target, enable_wal=False)
        try:
            app_id = connection.execute("PRAGMA application_id").fetchone()[0]
            schema_version = connection.execute("PRAGMA user_version").fetchone()[0]
            if app_id != _APPLICATION_ID or schema_version != _SCHEMA_VERSION:
                raise MemoryFormatError("File is not a supported HEA encrypted-memory database")
            table_names = {
                row["name"] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if not {"metadata", "nonce_registry", "encrypted_records"}.issubset(table_names):
                raise MemoryFormatError("Memory database is missing required tables")
            required_columns = {
                "metadata": {"key", "value"},
                "nonce_registry": {"nonce"},
                "encrypted_records": {"record_id", "version", "nonce", "ciphertext"},
            }
            for table, expected_columns in required_columns.items():
                actual_columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})").fetchall()}
                if not expected_columns.issubset(actual_columns):
                    raise MemoryFormatError(f"Memory database table {table!r} has an incompatible layout")
            rows = connection.execute("SELECT key, value FROM metadata").fetchall()
            try:
                metadata = {row["key"]: bytes(row["value"]).decode("utf-8") for row in rows}
            except (TypeError, UnicodeDecodeError) as exc:
                raise MemoryFormatError("Memory metadata contains invalid values") from exc
            required = {
                "db_id", "schema_version", "kdf", "kdf_parameters", "salt",
                "key_check_nonce", "key_check_ciphertext", "created_at",
            }
            if set(metadata) != required or metadata["schema_version"] != str(_SCHEMA_VERSION) or metadata["kdf"] != "argon2id":
                raise MemoryFormatError("Memory metadata is incomplete or unsupported")
            try:
                db_id = metadata["db_id"]
                UUID(db_id)
                salt = bytes.fromhex(metadata["salt"])
                nonce = bytes.fromhex(metadata["key_check_nonce"])
                ciphertext = bytes.fromhex(metadata["key_check_ciphertext"])
            except (ValueError, TypeError) as exc:
                raise MemoryFormatError("Memory key metadata is malformed") from exc
            if len(salt) != _SALT_BYTES or len(nonce) != _NONCE_BYTES or len(ciphertext) < 16:
                raise MemoryFormatError("Memory key metadata has invalid lengths")
            nonce_registered = connection.execute(
                "SELECT 1 FROM nonce_registry WHERE nonce=?", (nonce,)
            ).fetchone()
            if nonce_registered is None:
                raise MemoryFormatError("Memory key-check nonce is not registered")
            params = KDFParameters.from_json(metadata["kdf_parameters"])
            key = cls._derive_key(passphrase_bytes, salt, params)
            aad = f"HEA-MEMORY-KEY-CHECK:v1:{db_id}".encode("utf-8")
            try:
                check = AESGCM(key).decrypt(nonce, ciphertext, aad)
            except InvalidTag as exc:
                raise IncorrectPassphraseError("Incorrect passphrase or damaged key-check metadata") from exc
            if not hmac.compare_digest(check, _KEY_CHECK):
                raise IncorrectPassphraseError("Incorrect passphrase or invalid key-check metadata")
            journal_mode = connection.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            if str(journal_mode).lower() != "wal":
                raise MemoryFormatError("SQLite could not enable WAL mode")
            return cls(target, connection, key, db_id)
        except Exception:
            connection.close()
            raise

    @staticmethod
    def _secure_sidecars(path: Path) -> None:
        for candidate in (path, Path(str(path) + "-wal"), Path(str(path) + "-shm")):
            descriptor = None
            try:
                flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                if not hasattr(os, "O_NOFOLLOW") and candidate.is_symlink():
                    continue
                descriptor = os.open(candidate, flags)
                metadata = os.fstat(descriptor)
                if stat.S_ISREG(metadata.st_mode):
                    os.fchmod(descriptor, 0o600)
            except OSError:
                pass
            finally:
                if descriptor is not None:
                    os.close(descriptor)

    def _ensure_open(self) -> None:
        if self._closed:
            raise MemoryStoreError("Memory store is closed")

    def _reserve_nonce(self) -> bytes:
        for _ in range(16):
            nonce = os.urandom(_NONCE_BYTES)
            try:
                self._connection.execute("INSERT INTO nonce_registry(nonce) VALUES (?)", (nonce,))
                return nonce
            except sqlite3.IntegrityError:
                continue
        raise MemoryStoreError("Could not reserve a unique AES-GCM nonce")

    def _aad(self, record_id: str, version: int) -> bytes:
        return f"HEA-MEMORY-RECORD:v1:{self._db_id}:{record_id}:{version}".encode("utf-8")

    def _encode_record(self, record: MemoryRecord) -> tuple[bytes, bytes]:
        raw = json.dumps(record.to_payload(), ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
        if len(raw) > _RECORD_LIMIT_BYTES:
            raise ValueError("serialized record exceeds the 1 MiB record limit")
        nonce = self._reserve_nonce()
        ciphertext = AESGCM(bytes(self._key)).encrypt(nonce, raw, self._aad(record.record_id, record.version))
        return nonce, ciphertext

    def _decode_row(self, row: sqlite3.Row) -> MemoryRecord:
        record_id = row["record_id"]
        version = row["version"]
        try:
            raw = AESGCM(bytes(self._key)).decrypt(
                bytes(row["nonce"]), bytes(row["ciphertext"]), self._aad(record_id, version)
            )
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError("record payload is not an object")
            record = MemoryRecord.from_payload(payload)
        except InvalidTag as exc:
            raise MemoryIntegrityError(f"Encrypted record {record_id} version {version} failed authentication") from exc
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
            if isinstance(exc, MemoryIntegrityError):
                raise
            raise MemoryIntegrityError(f"Encrypted record {record_id} version {version} is malformed") from exc
        if record.record_id != record_id or record.version != version:
            raise MemoryIntegrityError("Encrypted record identity does not match its database index")
        return record

    def upsert(
        self,
        record_id: str,
        kind: MemoryKind,
        content: str,
        *,
        source: str,
        confidence: float = 1.0,
        importance: float = 0.5,
        sensitivity: str = "PRIVATE",
        tags: Iterable[str] = (),
    ) -> MemoryRecord:
        """Atomically create or version a record with a caller-stable identity.

        BEGIN IMMEDIATE serializes the read/modify/write sequence across
        independent SQLite connections and processes. A stable ID cannot be
        rebound to another record kind, source or sensitivity.
        """
        self._ensure_open()
        if isinstance(tags, str):
            raise ValueError("tags must be an iterable of tag strings, not one string")
        candidate = MemoryRecord(
            record_id=record_id,
            kind=kind,
            content=content,
            source=source,
            created_at=datetime.now(timezone.utc).isoformat(),
            confidence=confidence,
            importance=importance,
            sensitivity=sensitivity,
            tags=tuple(tags),
            version=1,
        )
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                row = self._connection.execute(
                    "SELECT record_id, version, nonce, ciphertext FROM encrypted_records "
                    "WHERE record_id=? ORDER BY version DESC LIMIT 1",
                    (record_id,),
                ).fetchone()
                if row is None:
                    record = candidate
                else:
                    previous = self._decode_row(row)
                    if (
                        previous.kind is not kind
                        or previous.source != source
                        or previous.sensitivity != sensitivity
                    ):
                        raise MemoryIntegrityError(
                            "stable record ID is already bound to different metadata"
                        )
                    record = replace(
                        previous,
                        content=candidate.content,
                        created_at=candidate.created_at,
                        confidence=candidate.confidence,
                        importance=candidate.importance,
                        tags=candidate.tags,
                        version=previous.version + 1,
                    )
                nonce, ciphertext = self._encode_record(record)
                self._connection.execute(
                    "INSERT INTO encrypted_records(record_id, version, nonce, ciphertext) "
                    "VALUES (?, ?, ?, ?)",
                    (record.record_id, record.version, nonce, ciphertext),
                )
                self._connection.execute("COMMIT")
            except Exception:
                if self._connection.in_transaction:
                    self._connection.execute("ROLLBACK")
                raise
            self._secure_sidecars(self.path)
        return record

    def add(
        self,
        kind: MemoryKind,
        content: str,
        *,
        source: str,
        confidence: float = 1.0,
        importance: float = 0.5,
        sensitivity: str = "PRIVATE",
        tags: Iterable[str] = (),
    ) -> MemoryRecord:
        self._ensure_open()
        if isinstance(tags, str):
            raise ValueError("tags must be an iterable of tag strings, not one string")
        record = MemoryRecord(
            record_id=str(uuid4()),
            kind=kind,
            content=content,
            source=source,
            created_at=datetime.now(timezone.utc).isoformat(),
            confidence=confidence,
            importance=importance,
            sensitivity=sensitivity,
            tags=tuple(tags),
            version=1,
        )
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                nonce, ciphertext = self._encode_record(record)
                self._connection.execute(
                    "INSERT INTO encrypted_records(record_id, version, nonce, ciphertext) VALUES (?, ?, ?, ?)",
                    (record.record_id, record.version, nonce, ciphertext),
                )
                self._connection.execute("COMMIT")
            except Exception:
                self._connection.execute("ROLLBACK")
                raise
            self._secure_sidecars(self.path)
        return record

    def get(self, record_id: str, version: int | None = None) -> MemoryRecord | None:
        self._ensure_open()
        with self._lock:
            if version is None:
                row = self._connection.execute(
                    "SELECT record_id, version, nonce, ciphertext FROM encrypted_records WHERE record_id=? ORDER BY version DESC LIMIT 1",
                    (record_id,),
                ).fetchone()
            else:
                row = self._connection.execute(
                    "SELECT record_id, version, nonce, ciphertext FROM encrypted_records WHERE record_id=? AND version=?",
                    (record_id, version),
                ).fetchone()
            return self._decode_row(row) if row is not None else None

    def history(self, record_id: str) -> tuple[MemoryRecord, ...]:
        self._ensure_open()
        with self._lock:
            rows = self._connection.execute(
                "SELECT record_id, version, nonce, ciphertext FROM encrypted_records WHERE record_id=? ORDER BY version ASC",
                (record_id,),
            ).fetchall()
            return tuple(self._decode_row(row) for row in rows)

    def update(
        self,
        record_id: str,
        content: str,
        *,
        source: str | None = None,
        confidence: float | None = None,
        importance: float | None = None,
        sensitivity: str | None = None,
        tags: Iterable[str] | None = None,
    ) -> MemoryRecord:
        self._ensure_open()
        if not isinstance(content, str) or not content.strip():
            raise ValueError("content must be a non-empty string")
        if isinstance(tags, str):
            raise ValueError("tags must be an iterable of tag strings, not one string")
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                row = self._connection.execute(
                    "SELECT record_id, version, nonce, ciphertext FROM encrypted_records WHERE record_id=? ORDER BY version DESC LIMIT 1",
                    (record_id,),
                ).fetchone()
                if row is None:
                    raise MemoryRecordNotFound(record_id)
                previous = self._decode_row(row)
                updated = replace(
                    previous,
                    content=content,
                    source=source if source is not None else previous.source,
                    created_at=datetime.now(timezone.utc).isoformat(),
                    confidence=confidence if confidence is not None else previous.confidence,
                    importance=importance if importance is not None else previous.importance,
                    sensitivity=sensitivity if sensitivity is not None else previous.sensitivity,
                    tags=tuple(tags) if tags is not None else previous.tags,
                    version=previous.version + 1,
                )
                nonce, ciphertext = self._encode_record(updated)
                self._connection.execute(
                    "INSERT INTO encrypted_records(record_id, version, nonce, ciphertext) VALUES (?, ?, ?, ?)",
                    (updated.record_id, updated.version, nonce, ciphertext),
                )
                self._connection.execute("COMMIT")
            except Exception:
                self._connection.execute("ROLLBACK")
                raise
            self._secure_sidecars(self.path)
            return updated

    def list_records(
        self,
        *,
        kind: MemoryKind | None = None,
        query: str | None = None,
        limit: int = 100,
    ) -> tuple[MemoryRecord, ...]:
        self._ensure_open()
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be an integer from 1 to 1000")
        if kind is not None and not isinstance(kind, MemoryKind):
            raise ValueError("kind must be a MemoryKind or None")
        if query is not None and (not isinstance(query, str) or len(query) > 256):
            raise ValueError("query must be a string of at most 256 characters")
        needle = query.casefold() if query else None
        matches: list[MemoryRecord] = []
        with self._lock:
            cursor = self._connection.execute("""
                SELECT r.record_id, r.version, r.nonce, r.ciphertext
                FROM encrypted_records AS r
                JOIN (
                    SELECT record_id, MAX(version) AS version
                    FROM encrypted_records GROUP BY record_id
                ) AS latest
                ON latest.record_id = r.record_id AND latest.version = r.version
            """)
            # Stream rows and retain only the best `limit` candidates instead of
            # loading every decrypted memory record into RAM.
            for row in cursor:
                record = self._decode_row(row)
                if kind is not None and record.kind is not kind:
                    continue
                if needle and not (
                    needle in record.content.casefold()
                    or needle in record.source.casefold()
                    or any(needle in tag.casefold() for tag in record.tags)
                ):
                    continue
                matches.append(record)
                if len(matches) > limit * 2:
                    matches.sort(key=lambda item: (item.created_at, item.record_id), reverse=True)
                    del matches[limit:]
        matches.sort(key=lambda item: (item.created_at, item.record_id), reverse=True)
        return tuple(matches[:limit])

    def forget(self, record_id: str) -> int:
        """Delete all active database versions; this is not a backup/forensic-erasure guarantee."""
        self._ensure_open()
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                cursor = self._connection.execute("DELETE FROM encrypted_records WHERE record_id=?", (record_id,))
                removed = cursor.rowcount
                self._connection.execute("COMMIT")
            except Exception:
                self._connection.execute("ROLLBACK")
                raise
            self._connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            self._connection.execute("VACUUM")
            self._secure_sidecars(self.path)
            return removed

    @property
    def record_count(self) -> int:
        self._ensure_open()
        with self._lock:
            return int(self._connection.execute("SELECT COUNT(DISTINCT record_id) FROM encrypted_records").fetchone()[0])

    def backup(self, destination: str | Path) -> Path:
        """Create a consistent encrypted SQLite backup without overwriting files."""
        self._ensure_open()
        requested = Path(destination).expanduser().absolute()
        if requested == self.path or requested.resolve(strict=False) == self.path:
            raise MemoryStoreError("Backup destination must differ from the active database")
        target = self._prepare_new_path(requested)
        target_connection = None
        try:
            with self._lock:
                target_connection = sqlite3.connect(target)
                self._connection.backup(target_connection)
                target_connection.close()
                target_connection = None
            os.chmod(target, 0o600)
            self._secure_sidecars(target)
            return target
        except Exception:
            if target_connection is not None:
                target_connection.close()
            for suffix in ("", "-wal", "-shm"):
                Path(str(target) + suffix).unlink(missing_ok=True)
            raise

    def close(self) -> None:
        if self._closed:
            return
        with self._lock:
            try:
                self._connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except sqlite3.Error:
                pass
            self._connection.close()
            for index in range(len(self._key)):
                self._key[index] = 0
            self._closed = True
            self._secure_sidecars(self.path)

    def __enter__(self) -> "EncryptedMemoryStore":
        self._ensure_open()
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        self.close()
