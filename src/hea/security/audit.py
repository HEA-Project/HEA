"""Append-only, hash-chained audit log for security decisions."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat
from threading import RLock
from typing import Any


class AuditLogError(RuntimeError):
    """Raised when the audit chain is invalid or cannot be persisted."""


_ZERO_HASH = "0" * 64
_MAX_AUDIT_RECORD_BYTES = 8_192


class HashChainAuditLog:
    """Single-writer, tamper-evident JSONL audit log.

    This detects modification or reordering of existing records; it does not
    protect against an attacker who can rewrite the entire file and its anchor.
    Keep the file inside a host-controlled directory with restrictive permissions.
    """

    def __init__(self, path: str | Path) -> None:
        requested = Path(path).expanduser().absolute()
        try:
            requested.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            parent = requested.parent.resolve(strict=True)
            parent_metadata = parent.stat()
        except (OSError, RuntimeError, ValueError) as exc:
            raise AuditLogError("Audit log parent directory is unavailable") from exc
        if not stat.S_ISDIR(parent_metadata.st_mode):
            raise AuditLogError("Audit log parent must be a directory")
        if parent_metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            raise AuditLogError("Audit log parent must not be group-writable or world-writable")
        self.path = parent / requested.name
        self._lock = RLock()
        self._last_hash = _ZERO_HASH
        if self.path.exists() or self.path.is_symlink():
            valid, last_hash = self.verify()
            if not valid:
                raise AuditLogError("Existing audit log failed hash-chain verification")
            self._last_hash = last_hash

    @staticmethod
    def _canonical(record: dict[str, Any]) -> bytes:
        return json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def append(self, *, actor: str, action: str, decision: str, resource: str, reason: str) -> str:
        values = {"actor": actor, "action": action, "decision": decision, "resource": resource, "reason": reason}
        if any(not isinstance(value, str) or not value.strip() for value in values.values()):
            raise AuditLogError("Audit fields must be non-empty strings")
        if decision not in {"ALLOW", "DENY"}:
            raise AuditLogError("decision must be ALLOW or DENY")

        with self._lock:
            entry = {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                **values,
                "previous_hash": self._last_hash,
            }
            entry_hash = hashlib.sha256(self._canonical(entry)).hexdigest()
            serialized = {**entry, "record_hash": entry_hash}
            line = self._canonical(serialized) + b"\n"
            if len(line) > _MAX_AUDIT_RECORD_BYTES:
                raise AuditLogError("Audit record exceeds the configured size limit")
            flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0)
            try:
                if not hasattr(os, "O_NOFOLLOW") and self.path.is_symlink():
                    raise OSError("refusing to append through a symbolic link")
                fd = os.open(self.path, flags, 0o600)
                try:
                    metadata = os.fstat(fd)
                    if not stat.S_ISREG(metadata.st_mode):
                        raise OSError("audit log is not a regular file")
                    os.fchmod(fd, 0o600)
                    view = memoryview(line)
                    while view:
                        written = os.write(fd, view)
                        if written <= 0:
                            raise OSError("short write to audit log")
                        view = view[written:]
                    os.fsync(fd)
                finally:
                    os.close(fd)
            except OSError as exc:
                raise AuditLogError(f"Cannot append audit record: {exc}") from exc
            self._last_hash = entry_hash
            return entry_hash

    def verify(self) -> tuple[bool, str]:
        previous_hash = _ZERO_HASH
        if not self.path.exists() and not self.path.is_symlink():
            return True, previous_hash
        descriptor = None
        try:
            flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            if not hasattr(os, "O_NOFOLLOW") and self.path.is_symlink():
                raise OSError("refusing to verify through a symbolic link")
            descriptor = os.open(self.path, flags)
            metadata = os.fstat(descriptor)
            if not stat.S_ISREG(metadata.st_mode):
                raise OSError("audit log is not a regular file")
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "r", encoding="utf-8") as handle:
                descriptor = None
                line_number = 0
                while True:
                    line = handle.readline(_MAX_AUDIT_RECORD_BYTES + 1)
                    if not line:
                        break
                    line_number += 1
                    if len(line.encode("utf-8")) > _MAX_AUDIT_RECORD_BYTES:
                        raise AuditLogError(f"Audit record exceeds the size limit at line {line_number}")
                    if not line.strip():
                        raise AuditLogError(f"Blank audit line at {line_number}")
                    record = json.loads(line)
                    if not isinstance(record, dict):
                        raise AuditLogError(f"Invalid audit record at line {line_number}")
                    record_hash = record.pop("record_hash", None)
                    if record.get("previous_hash") != previous_hash:
                        raise AuditLogError(f"Broken previous_hash at line {line_number}")
                    expected = hashlib.sha256(self._canonical(record)).hexdigest()
                    if not isinstance(record_hash, str) or record_hash != expected:
                        raise AuditLogError(f"Invalid record_hash at line {line_number}")
                    previous_hash = record_hash
        except (OSError, json.JSONDecodeError, TypeError, AttributeError) as exc:
            raise AuditLogError(f"Cannot verify audit log: {exc}") from exc
        except AuditLogError:
            raise
        finally:
            if descriptor is not None:
                os.close(descriptor)
        return True, previous_hash
