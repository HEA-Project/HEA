"""Typed, bounded KPSP incident records and one-way incident latch."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import json
import os
from pathlib import Path
import re
import tempfile
from threading import Lock
from uuid import UUID, uuid4

class IncidentCode(str, Enum):
    CORE = "KPSP-CORE-001"
    SECURITY = "KPSP-SEC-001"
    AUDIT = "KPSP-AUDIT-001"
    MEMORY = "KPSP-MEM-001"
    MODULE = "KPSP-MOD-001"
    WATCHDOG = "KPSP-WATCH-001"
    UNEXPECTED_EXIT = "KPSP-EXIT-001"

_CATALOG = {
    IncidentCode.CORE.value: ("CRITICAL", "A core HEA runtime component failed. HEA has stopped."),
    IncidentCode.SECURITY.value: ("CRITICAL", "A security invariant could not be verified. HEA has stopped."),
    IncidentCode.AUDIT.value: ("CRITICAL", "Required security auditing is unavailable. Protected operations have been blocked."),
    IncidentCode.MEMORY.value: ("CRITICAL", "Encrypted memory could not be verified. Memory-dependent features have been disabled."),
    IncidentCode.MODULE.value: ("CRITICAL", "A required HEA module could not complete its lifecycle safely."),
    IncidentCode.WATCHDOG.value: ("FATAL", "The HEA worker stopped responding. The supervisor contained the worker."),
    IncidentCode.UNEXPECTED_EXIT.value: ("FATAL", "The HEA worker exited unexpectedly. The supervisor recorded the incident."),
}
_COMPONENT_RE = re.compile(r"^[a-zA-Z0-9_.:-]{1,64}$")
_HOST_STATES = {"STOPPED", "STARTING", "RUNNING", "STOPPING", "FAILED", "UNKNOWN"}
_CLEANUP_STATES = {"complete", "partial", "failed", "not_attempted", "unknown"}

@dataclass(frozen=True, slots=True)
class Incident:
    schema_version: str
    incident_id: str
    code: str
    severity: str
    occurred_at: str
    component: str
    host_state: str
    summary: str
    actions_blocked: bool
    cleanup_status: str
    timed_out_modules: tuple[str, ...] = ()
    failed_modules: tuple[str, ...] = ()
    worker_exit_code: int | None = None
    diagnostic_ref: str | None = None

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        if self.schema_version != "hea.kpsp.incident.v1":
            raise ValueError("Unsupported KPSP incident schema version")
        try:
            UUID(self.incident_id)
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("incident_id must be a UUID") from exc
        if not isinstance(self.code, str) or self.code not in _CATALOG:
            raise ValueError("Unknown KPSP incident code")
        expected_severity, expected_summary = _CATALOG[self.code]
        if self.severity != expected_severity:
            raise ValueError("Incident severity does not match the incident catalogue")
        if self.summary != expected_summary:
            raise ValueError("Incident summary must be the fixed, redacted catalogue message")
        if not isinstance(self.occurred_at, str):
            raise ValueError("occurred_at must be an ISO-8601 timestamp")
        try:
            timestamp = datetime.fromisoformat(self.occurred_at.replace("Z", "+00:00"))
        except (ValueError, TypeError) as exc:
            raise ValueError("occurred_at must be an ISO-8601 timestamp") from exc
        if timestamp.tzinfo is None:
            raise ValueError("occurred_at must include a timezone")
        if not isinstance(self.component, str) or not _COMPONENT_RE.fullmatch(self.component):
            raise ValueError("component contains invalid characters")
        if not isinstance(self.host_state, str) or self.host_state not in _HOST_STATES:
            raise ValueError("Invalid host_state")
        if not isinstance(self.actions_blocked, bool):
            raise ValueError("actions_blocked must be a boolean")
        if not isinstance(self.cleanup_status, str) or self.cleanup_status not in _CLEANUP_STATES:
            raise ValueError("Invalid cleanup status")
        for values, label in ((self.timed_out_modules, "timed_out_modules"), (self.failed_modules, "failed_modules")):
            if not isinstance(values, tuple) or len(values) > 64:
                raise ValueError(f"{label} must be a tuple of at most 64 module IDs")
            if any(not isinstance(value, str) or not _COMPONENT_RE.fullmatch(value) for value in values):
                raise ValueError(f"{label} contains an invalid module ID")
            if len(set(values)) != len(values):
                raise ValueError(f"{label} must contain unique values")
        if self.worker_exit_code is not None:
            if isinstance(self.worker_exit_code, bool) or not isinstance(self.worker_exit_code, int):
                raise ValueError("worker_exit_code must be an integer or null")
            if not -255 <= self.worker_exit_code <= 255:
                raise ValueError("worker_exit_code is outside the allowed range")
        if self.diagnostic_ref is not None:
            if not isinstance(self.diagnostic_ref, str):
                raise ValueError("diagnostic_ref must be a string or null")
            if len(self.diagnostic_ref) > 180 or not re.fullmatch(r"[a-zA-Z0-9_./:-]*", self.diagnostic_ref):
                raise ValueError("diagnostic_ref contains invalid characters")

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "incident_id": self.incident_id,
            "code": self.code,
            "severity": self.severity,
            "occurred_at": self.occurred_at,
            "component": self.component,
            "host_state": self.host_state,
            "summary": self.summary,
            "actions_blocked": self.actions_blocked,
            "worker_exit_code": self.worker_exit_code,
            "cleanup": {
                "status": self.cleanup_status,
                "timed_out_modules": list(self.timed_out_modules),
                "failed_modules": list(self.failed_modules),
            },
            "diagnostic_ref": self.diagnostic_ref,
        }

    @classmethod
    def create(cls, code: IncidentCode | str, *, component: str = "runtime",
               host_state: str = "UNKNOWN", cleanup_status: str = "unknown",
               worker_exit_code: int | None = None) -> "Incident":
        code_value = code.value if isinstance(code, IncidentCode) else str(code)
        try:
            severity, summary = _CATALOG[code_value]
        except KeyError as exc:
            raise ValueError("Unknown KPSP incident code") from exc
        return cls(
            schema_version="hea.kpsp.incident.v1",
            incident_id=str(uuid4()),
            code=code_value,
            severity=severity,
            occurred_at=datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            component=component,
            host_state=host_state,
            summary=summary,
            actions_blocked=True,
            cleanup_status=cleanup_status,
            worker_exit_code=worker_exit_code,
        )

class IncidentLatch:
    """Thread-safe, one-shot latch. The first incident wins for a worker run."""
    def __init__(self) -> None:
        self._lock = Lock()
        self._incident: Incident | None = None

    @property
    def incident(self) -> Incident | None:
        with self._lock:
            return self._incident

    def trip(self, incident: Incident) -> bool:
        if not isinstance(incident, Incident):
            raise TypeError("incident must be an Incident")
        with self._lock:
            if self._incident is not None:
                return False
            self._incident = incident
            return True

def persist_incident(incident: Incident, directory: str | Path) -> Path:
    """Persist one redacted incident atomically with owner-only permissions."""
    incident.validate()
    target_dir = Path(directory).expanduser()
    target_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not target_dir.is_dir():
        raise OSError("KPSP incident path is not a directory")
    final_path = target_dir / f"{incident.incident_id}.json"
    payload = (json.dumps(incident.to_dict(), ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    fd, temporary_name = tempfile.mkstemp(prefix=".kpsp-", suffix=".tmp", dir=target_dir)
    temporary_path = Path(temporary_name)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, final_path)
        os.chmod(final_path, 0o600)
        try:
            dir_fd = os.open(target_dir, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    except Exception:
        try:
            temporary_path.unlink(missing_ok=True)
        finally:
            raise
    return final_path
