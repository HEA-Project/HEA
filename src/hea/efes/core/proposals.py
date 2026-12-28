"""Ephemeral, review-only inbox boundary for arbitrated EFES proposals.

This module does not integrate with ACP, execute actions, write memory or
grant capabilities. It gives a Host/application a bounded place to inspect
selected motivational proposals.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import Enum
import re
from threading import RLock
from typing import Any

from .arbitration import ArbitrationResult
from .motivation import MotivationalTendency


_SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
PROPOSAL_INBOX_ALGORITHM_VERSION = "efes-proposal-inbox-v1"
MAX_ACCEPTED_POLICIES = 64
MAX_INBOX_PENDING = 256


class ProposalInboxError(ValueError):
    """Raised when a proposal cannot be safely submitted or reviewed."""


class ProposalReviewStatus(str, Enum):
    PENDING = "pending"
    ACKNOWLEDGED = "acknowledged"
    DISMISSED = "dismissed"
    DEFERRED = "deferred"
    EXPIRED = "expired"


def _safe_id(value: object, name: str) -> str:
    if not isinstance(value, str) or not _SAFE_ID.fullmatch(value):
        raise ProposalInboxError(f"{name} must be a safe identifier")
    return value


def _utc(value: object, name: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ProposalInboxError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


@dataclass(frozen=True, slots=True)
class ProposalInboxConfig:
    """Explicit inbox allowlist and RAM capacity."""

    inbox_id: str
    version: str
    accepted_policy_ids: tuple[str, ...]
    max_pending: int = 64

    def __post_init__(self) -> None:
        object.__setattr__(self, "inbox_id", _safe_id(self.inbox_id, "inbox_id"))
        object.__setattr__(self, "version", _safe_id(self.version, "version"))
        if not isinstance(self.accepted_policy_ids, (tuple, list)) or not self.accepted_policy_ids:
            raise ProposalInboxError("accepted_policy_ids must be a non-empty sequence")
        policies = tuple(_safe_id(item, "policy_id") for item in self.accepted_policy_ids)
        if len(policies) > MAX_ACCEPTED_POLICIES or len(policies) != len(set(policies)):
            raise ProposalInboxError("policy allowlist must be unique and bounded")
        object.__setattr__(self, "accepted_policy_ids", policies)
        if isinstance(self.max_pending, bool) or not isinstance(self.max_pending, int):
            raise ProposalInboxError("max_pending must be an integer")
        if not 1 <= self.max_pending <= MAX_INBOX_PENDING:
            raise ProposalInboxError(f"max_pending must be within [1, {MAX_INBOX_PENDING}]")

    def to_dict(self) -> dict[str, Any]:
        return {
            "inbox_id": self.inbox_id,
            "version": self.version,
            "accepted_policy_ids": list(self.accepted_policy_ids),
            "max_pending": self.max_pending,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "ProposalInboxConfig":
        fields = {"inbox_id", "version", "accepted_policy_ids", "max_pending"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise ProposalInboxError("ProposalInboxConfig has missing or unexpected fields")
        if not isinstance(payload["accepted_policy_ids"], (tuple, list)):
            raise ProposalInboxError("accepted_policy_ids must be a JSON array")
        try:
            return cls(
                inbox_id=payload["inbox_id"],
                version=payload["version"],
                accepted_policy_ids=tuple(payload["accepted_policy_ids"]),
                max_pending=payload["max_pending"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, ProposalInboxError):
                raise
            raise ProposalInboxError("invalid serialized proposal inbox config") from exc


@dataclass(frozen=True, slots=True)
class ProposalInboxEntry:
    """One proposal awaiting explicit review, or its non-executing review status."""

    entry_id: str
    inbox_id: str
    tendency: MotivationalTendency
    policy_id: str
    policy_version: str
    submitted_at: datetime
    status: ProposalReviewStatus = ProposalReviewStatus.PENDING
    reviewed_at: datetime | None = None
    reviewer_id: str | None = None

    def __post_init__(self) -> None:
        for name in ("entry_id", "inbox_id", "policy_id", "policy_version"):
            object.__setattr__(self, name, _safe_id(getattr(self, name), name))
        if not isinstance(self.tendency, MotivationalTendency):
            raise TypeError("tendency must be a MotivationalTendency")
        if not isinstance(self.status, ProposalReviewStatus):
            raise ProposalInboxError("status must be a ProposalReviewStatus")
        submitted = _utc(self.submitted_at, "submitted_at")
        if not self.tendency.is_valid_at(submitted):
            raise ProposalInboxError("proposal must be valid at submission time")
        object.__setattr__(self, "submitted_at", submitted)
        if self.status is ProposalReviewStatus.PENDING:
            if self.reviewed_at is not None or self.reviewer_id is not None:
                raise ProposalInboxError("PENDING entries cannot have review metadata")
        else:
            if self.reviewed_at is None:
                raise ProposalInboxError("reviewed entries require reviewed_at")
            reviewed = _utc(self.reviewed_at, "reviewed_at")
            if reviewed < submitted:
                raise ProposalInboxError("review time cannot predate submission")
            object.__setattr__(self, "reviewed_at", reviewed)
            if self.reviewer_id is not None:
                object.__setattr__(
                    self, "reviewer_id", _safe_id(self.reviewer_id, "reviewer_id")
                )
            if self.status is not ProposalReviewStatus.EXPIRED and self.reviewer_id is None:
                raise ProposalInboxError("explicit review statuses require reviewer_id")

    @property
    def tendency_id(self) -> str:
        return self.tendency.tendency_id

    def to_dict(self) -> dict[str, Any]:
        """Serialize review metadata without any bearer credential.

        Reviewer credentials and tokens are deliberately absent from the inbox
        data model and therefore cannot be persisted by this method.
        """
        return {
            "entry_id": self.entry_id,
            "inbox_id": self.inbox_id,
            "tendency": self.tendency.to_dict(),
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "submitted_at": self.submitted_at.isoformat(),
            "status": self.status.value,
            "reviewed_at": (
                self.reviewed_at.isoformat() if self.reviewed_at is not None else None
            ),
            "reviewer_id": self.reviewer_id,
        }

    @classmethod
    def from_dict(cls, payload: object) -> "ProposalInboxEntry":
        fields = {
            "entry_id", "inbox_id", "tendency", "policy_id", "policy_version",
            "submitted_at", "status", "reviewed_at", "reviewer_id",
        }
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise ProposalInboxError(
                "ProposalInboxEntry has missing or unexpected fields"
            )
        try:
            return cls(
                entry_id=payload["entry_id"],
                inbox_id=payload["inbox_id"],
                tendency=MotivationalTendency.from_dict(payload["tendency"]),
                policy_id=payload["policy_id"],
                policy_version=payload["policy_version"],
                submitted_at=datetime.fromisoformat(payload["submitted_at"]),
                status=ProposalReviewStatus(payload["status"]),
                reviewed_at=(
                    datetime.fromisoformat(payload["reviewed_at"])
                    if payload["reviewed_at"] is not None else None
                ),
                reviewer_id=payload["reviewer_id"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, ProposalInboxError):
                raise
            raise ProposalInboxError(
                "invalid serialized proposal inbox entry"
            ) from exc


@dataclass(frozen=True, slots=True)
class ProposalInboxSnapshot:
    """Complete, credential-free snapshot of one review inbox."""

    config: ProposalInboxConfig
    entries: tuple[ProposalInboxEntry, ...]
    schema_version: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.config, ProposalInboxConfig):
            raise ProposalInboxError("config must be a ProposalInboxConfig")
        if isinstance(self.schema_version, bool) or not isinstance(self.schema_version, int) or self.schema_version != 1:
            raise ProposalInboxError("unsupported proposal inbox snapshot schema")
        entries = tuple(self.entries)
        if any(not isinstance(item, ProposalInboxEntry) for item in entries):
            raise ProposalInboxError("entries must contain ProposalInboxEntry objects")
        if sum(
            item.status is ProposalReviewStatus.PENDING for item in entries
        ) > self.config.max_pending:
            raise ProposalInboxError("snapshot exceeds pending inbox capacity")
        ids = [item.tendency_id for item in entries]
        if len(ids) != len(set(ids)):
            raise ProposalInboxError("snapshot contains duplicate tendency IDs")
        for entry in entries:
            if entry.inbox_id != self.config.inbox_id:
                raise ProposalInboxError("snapshot entry belongs to another inbox")
        object.__setattr__(self, "entries", entries)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "config": self.config.to_dict(),
            "entries": [entry.to_dict() for entry in self.entries],
        }

    @classmethod
    def from_dict(cls, payload: object) -> "ProposalInboxSnapshot":
        fields = {"schema_version", "config", "entries"}
        if not isinstance(payload, Mapping) or set(payload) != fields:
            raise ProposalInboxError(
                "ProposalInboxSnapshot has missing or unexpected fields"
            )
        if not isinstance(payload["entries"], (tuple, list)):
            raise ProposalInboxError("snapshot entries must be a JSON array")
        try:
            return cls(
                config=ProposalInboxConfig.from_dict(payload["config"]),
                entries=tuple(
                    ProposalInboxEntry.from_dict(item)
                    for item in payload["entries"]
                ),
                schema_version=payload["schema_version"],
            )
        except (TypeError, ValueError) as exc:
            if isinstance(exc, ProposalInboxError):
                raise
            raise ProposalInboxError(
                "invalid serialized proposal inbox snapshot"
            ) from exc


@dataclass(frozen=True, slots=True)
class ProposalInboxSubmission:
    """Receipt for a batch submission; no action is implied."""

    inbox_id: str
    added_entry_ids: tuple[str, ...]
    duplicate_tendency_ids: tuple[str, ...]
    expired_tendency_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "inbox_id", _safe_id(self.inbox_id, "inbox_id"))
        for name in ("added_entry_ids", "duplicate_tendency_ids", "expired_tendency_ids"):
            values = tuple(_safe_id(item, name) for item in getattr(self, name))
            if len(values) != len(set(values)):
                raise ProposalInboxError(f"{name} must not contain duplicates")
            object.__setattr__(self, name, values)


class ProposalInbox:
    """Thread-safe, caller-driven in-memory review inbox.

    Every compound read/modify/write operation is protected by one re-entrant
    lock. Snapshots and reads observe a consistent view, and capacity,
    deduplication and review transitions are linearizable within this process.
    The inbox remains review-only and does not provide persistence or execution.
    """

    def __init__(self, config: ProposalInboxConfig) -> None:
        if not isinstance(config, ProposalInboxConfig):
            raise TypeError("config must be a ProposalInboxConfig")
        self._config = config
        self._entries: dict[str, ProposalInboxEntry] = {}
        self._lock = RLock()

    @property
    def config(self) -> ProposalInboxConfig:
        return self._config

    def submit(
        self,
        result: ArbitrationResult,
        *,
        submitted_at: datetime,
    ) -> ProposalInboxSubmission:
        if not isinstance(result, ArbitrationResult):
            raise TypeError("result must be an ArbitrationResult")
        timestamp = _utc(submitted_at, "submitted_at")
        if result.policy_id not in self._config.accepted_policy_ids:
            raise ProposalInboxError("arbitration policy is not in the inbox allowlist")
        if timestamp < result.evaluated_at:
            raise ProposalInboxError("submission timestamp cannot predate arbitration")

        # Validation and the complete capacity/deduplication transaction share
        # one lock so concurrent submitters cannot exceed capacity or both add
        # the same tendency.
        with self._lock:
            added: list[ProposalInboxEntry] = []
            duplicates: list[str] = []
            expired: list[str] = []
            for tendency in result.selected:
                if (
                    tendency.episode_id != result.episode_id
                    or tendency.event_id != result.event_id
                    or tendency.appraisal_profile_id != result.appraisal_profile_id
                ):
                    raise ProposalInboxError(
                        "arbitration result contains mismatched tendency lineage"
                    )
                if not tendency.is_valid_at(timestamp):
                    expired.append(tendency.tendency_id)
                    continue
                if tendency.tendency_id in self._entries:
                    duplicates.append(tendency.tendency_id)
                    continue
                entry = ProposalInboxEntry(
                    entry_id=f"inbox:{tendency.tendency_id}",
                    inbox_id=self._config.inbox_id,
                    tendency=tendency,
                    policy_id=result.policy_id,
                    policy_version=result.policy_version,
                    submitted_at=timestamp,
                )
                added.append(entry)

            current_pending = sum(
                entry.status is ProposalReviewStatus.PENDING
                for entry in self._entries.values()
            )
            if current_pending + len(added) > self._config.max_pending:
                raise ProposalInboxError(
                    "proposal inbox capacity would be exceeded"
                )

            for entry in added:
                self._entries[entry.tendency_id] = entry

            return ProposalInboxSubmission(
                inbox_id=self._config.inbox_id,
                added_entry_ids=tuple(item.entry_id for item in added),
                duplicate_tendency_ids=tuple(duplicates),
                expired_tendency_ids=tuple(expired),
            )

    def refresh_expired(self, *, at: datetime) -> tuple[str, ...]:
        """Mark pending entries expired when explicitly called."""
        timestamp = _utc(at, "at")
        with self._lock:
            expired_ids: list[str] = []
            for tendency_id, entry in tuple(self._entries.items()):
                if (
                    entry.status is ProposalReviewStatus.PENDING
                    and timestamp >= entry.tendency.expires_at
                ):
                    self._entries[tendency_id] = replace(
                        entry,
                        status=ProposalReviewStatus.EXPIRED,
                        reviewed_at=timestamp,
                        reviewer_id=None,
                    )
                    expired_ids.append(tendency_id)
            return tuple(expired_ids)

    def review(
        self,
        tendency_id: str,
        *,
        status: ProposalReviewStatus,
        reviewer_id: str,
        reviewed_at: datetime,
    ) -> ProposalInboxEntry:
        if not isinstance(status, ProposalReviewStatus):
            raise TypeError("status must be a ProposalReviewStatus")
        if status not in (
            ProposalReviewStatus.ACKNOWLEDGED,
            ProposalReviewStatus.DISMISSED,
            ProposalReviewStatus.DEFERRED,
        ):
            raise ProposalInboxError(
                "review status must be ACKNOWLEDGED, DISMISSED or DEFERRED"
            )
        safe_tendency_id = _safe_id(tendency_id, "tendency_id")
        safe_reviewer_id = _safe_id(reviewer_id, "reviewer_id")
        timestamp = _utc(reviewed_at, "reviewed_at")

        # Only one reviewer can transition a PENDING entry. Later reviewers
        # observe the committed terminal state and receive a clear rejection.
        with self._lock:
            entry = self._entries.get(safe_tendency_id)
            if entry is None:
                raise KeyError(safe_tendency_id)
            if entry.status is not ProposalReviewStatus.PENDING:
                raise ProposalInboxError("only PENDING proposals can be reviewed")
            if timestamp < entry.submitted_at:
                raise ProposalInboxError(
                    "review timestamp cannot predate submission"
                )
            if timestamp >= entry.tendency.expires_at:
                expired = replace(
                    entry,
                    status=ProposalReviewStatus.EXPIRED,
                    reviewed_at=timestamp,
                    reviewer_id=None,
                )
                self._entries[safe_tendency_id] = expired
                return expired
            updated = replace(
                entry,
                status=status,
                reviewed_at=timestamp,
                reviewer_id=safe_reviewer_id,
            )
            self._entries[safe_tendency_id] = updated
            return updated

    def get(self, tendency_id: str) -> ProposalInboxEntry:
        safe_tendency_id = _safe_id(tendency_id, "tendency_id")
        with self._lock:
            return self._entries[safe_tendency_id]

    def list_entries(
        self,
        *,
        status: ProposalReviewStatus | None = None,
    ) -> tuple[ProposalInboxEntry, ...]:
        if status is not None and not isinstance(status, ProposalReviewStatus):
            raise TypeError("status must be a ProposalReviewStatus or None")
        with self._lock:
            entries = tuple(self._entries.values())
        if status is not None:
            entries = tuple(item for item in entries if item.status is status)
        return tuple(
            sorted(entries, key=lambda item: (item.submitted_at, item.entry_id))
        )

    def list_pending(self) -> tuple[ProposalInboxEntry, ...]:
        return self.list_entries(status=ProposalReviewStatus.PENDING)

    def snapshot(self) -> ProposalInboxSnapshot:
        """Return an immutable, credential-free and internally consistent copy."""
        with self._lock:
            entries = tuple(
                sorted(
                    self._entries.values(),
                    key=lambda item: (item.submitted_at, item.entry_id),
                )
            )
        return ProposalInboxSnapshot(config=self._config, entries=entries)

    def restore(
        self,
        snapshot: ProposalInboxSnapshot,
        *,
        replace: bool = False,
    ) -> None:
        """Atomically replace/populate the inbox from a validated snapshot.

        The whole-state replacement is explicit and never merges entries. The
        configured inbox ID and version must match the snapshot, every entry
        policy must still be allowlisted and pending capacity must be respected.
        """
        if not isinstance(snapshot, ProposalInboxSnapshot):
            raise TypeError("snapshot must be a ProposalInboxSnapshot")
        if (
            snapshot.config.inbox_id != self._config.inbox_id
            or snapshot.config.version != self._config.version
        ):
            raise ProposalInboxError(
                "snapshot inbox identity or version does not match"
            )
        entries: dict[str, ProposalInboxEntry] = {}
        for entry in snapshot.entries:
            if entry.policy_id not in self._config.accepted_policy_ids:
                raise ProposalInboxError(
                    "snapshot references an arbitration policy that is not allowlisted"
                )
            if entry.tendency_id in entries:
                raise ProposalInboxError("snapshot contains duplicate tendency IDs")
            entries[entry.tendency_id] = entry
        pending = sum(
            entry.status is ProposalReviewStatus.PENDING
            for entry in entries.values()
        )
        if pending > self._config.max_pending:
            raise ProposalInboxError("snapshot exceeds pending inbox capacity")

        with self._lock:
            if self._entries and not replace:
                raise ProposalInboxError(
                    "cannot restore into a non-empty inbox without replace=True"
                )
            self._entries = entries
