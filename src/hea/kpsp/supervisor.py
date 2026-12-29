"""POSIX process supervisor for the HEA worker.

The supervisor owns the worker process and its private socketpair IPC channel.
It never executes commands received from the worker and only signals the child
PID. The child stays attached to the terminal so the interactive runtime can read
user input; no process group or unrelated desktop application is signalled.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import select
import signal
import socket
import subprocess
import time
from collections.abc import Callable, Sequence

from hea.kpsp.incident import Incident, IncidentCode, IncidentLatch, persist_incident

_COMPONENT_RE = re.compile(r"^[a-zA-Z0-9_.:-]{1,64}$")
_ALLOWED_WORKER_CODES = {"KPSP-CORE-001"}
_MAX_IPC_BUFFER = 8192


class KPSPSupervisorError(RuntimeError):
    """Raised when the supervisor cannot safely create or monitor its worker."""


@dataclass(frozen=True, slots=True)
class KPSPSettings:
    enabled: bool = True
    heartbeat_interval_seconds: float = 2.0
    heartbeat_timeout_seconds: float = 15.0
    startup_timeout_seconds: float = 30.0
    shutdown_timeout_seconds: float = 5.0
    show_gui: bool = True
    incident_dir: str | Path = "logs/kpsp/incidents"

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool) or not isinstance(self.show_gui, bool):
            raise ValueError("KPSP enabled and show_gui must be booleans")
        values = (
            ("heartbeat_interval_seconds", self.heartbeat_interval_seconds, 0.1, 30.0),
            ("heartbeat_timeout_seconds", self.heartbeat_timeout_seconds, 0.2, 300.0),
            ("startup_timeout_seconds", self.startup_timeout_seconds, 1.0, 300.0),
            ("shutdown_timeout_seconds", self.shutdown_timeout_seconds, 0.1, 60.0),
        )
        for name, value, low, high in values:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise ValueError(f"{name} must be between {low} and {high}")
        if self.heartbeat_timeout_seconds < self.heartbeat_interval_seconds * 2:
            raise ValueError("heartbeat_timeout_seconds must be at least twice the heartbeat interval")
        if not isinstance(self.incident_dir, (str, Path)) or not str(self.incident_dir).strip():
            raise ValueError("incident_dir must be a non-empty path")


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON object key")
        result[key] = value
    return result


def _parse_message(raw: bytes) -> dict[str, object] | None:
    if not raw or len(raw) > 2048:
        return None
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json_object)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return None
    if not isinstance(value, dict) or not isinstance(value.get("type"), str):
        return None
    kind = value["type"]
    if kind in {"ready", "heartbeat", "clean_exit"}:
        return value if set(value) == {"type"} else None
    if kind == "incident":
        if set(value) != {"type", "code", "component", "host_state"}:
            return None
        code = value["code"]
        component = value["component"]
        host_state = value["host_state"]
        if not isinstance(code, str) or code not in _ALLOWED_WORKER_CODES:
            return None
        if not isinstance(component, str) or not _COMPONENT_RE.fullmatch(component):
            return None
        if not isinstance(host_state, str) or host_state not in {"STOPPED", "STARTING", "RUNNING", "STOPPING", "FAILED", "UNKNOWN"}:
            return None
        return value
    return None


def _signal_worker(process: subprocess.Popen, sig: int) -> None:
    """Signal only the HEA worker; the parent must remain attached to the terminal."""
    if process.poll() is not None:
        return
    try:
        process.send_signal(sig)
    except OSError:
        pass


def _terminate_worker(process: subprocess.Popen, grace_seconds: float) -> bool:
    """Terminate only the HEA worker process; return True when it exits."""
    _signal_worker(process, signal.SIGTERM)
    try:
        process.wait(timeout=max(0.05, grace_seconds))
        return True
    except subprocess.TimeoutExpired:
        _signal_worker(process, signal.SIGKILL)
        try:
            process.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            return False
        return False


def _present(incident: Incident, settings: KPSPSettings) -> None:
    from hea.kpsp.screen import show_incident_screen
    show_incident_screen(incident, show_gui=settings.show_gui)


def run_supervised(
    command: Sequence[str],
    settings: KPSPSettings | None = None,
    *,
    presenter: Callable[[Incident, KPSPSettings], None] | None = None,
) -> int:
    """Run one child process, monitor its lease, persist and present incidents.

    Commands are passed as an argv sequence; a shell is never involved.
    """
    policy = settings or KPSPSettings()
    if not policy.enabled:
        completed = subprocess.run(list(command), check=False)
        return int(completed.returncode)
    if os.name != "posix" or not hasattr(socket, "socketpair"):
        raise KPSPSupervisorError("KPSP process isolation currently requires a POSIX platform")
    if not command or any(not isinstance(part, str) or not part for part in command):
        raise ValueError("command must be a non-empty argv sequence")

    parent_channel, worker_channel = socket.socketpair()
    worker_channel.set_inheritable(True)
    child_env = os.environ.copy()
    child_env["HEA_KPSP_IPC_FD"] = str(worker_channel.fileno())
    child_env["HEA_KPSP_HEARTBEAT_SECONDS"] = str(policy.heartbeat_interval_seconds)
    started_at = time.monotonic()
    try:
        process = subprocess.Popen(
            list(command),
            stdin=None,
            stdout=None,
            stderr=None,
            env=child_env,
            close_fds=True,
            pass_fds=(worker_channel.fileno(),),
            start_new_session=False,
        )
    except OSError as exc:
        parent_channel.close()
        worker_channel.close()
        raise KPSPSupervisorError(f"Could not start the isolated HEA worker: {exc}") from exc
    worker_channel.close()
    parent_channel.setblocking(False)

    ready = False
    clean_exit = False
    last_heartbeat = started_at
    buffer = bytearray()
    incident_code: str | None = None
    incident_component = "runtime"
    incident_host_state = "UNKNOWN"
    shutdown_deadline: float | None = None
    cleanup_status = "unknown"
    forced_termination = False
    latch = IncidentLatch()
    return_code: int | None = None

    try:
        while True:
            now = time.monotonic()
            readable, _, _ = select.select([parent_channel], [], [], 0.1)
            if readable:
                try:
                    chunk = parent_channel.recv(4096)
                except BlockingIOError:
                    chunk = b""
                if chunk:
                    buffer.extend(chunk)
                    if len(buffer) > _MAX_IPC_BUFFER:
                        buffer.clear()
                    else:
                        while b"\n" in buffer:
                            raw, _, remainder = buffer.partition(b"\n")
                            buffer[:] = remainder
                            if not raw:
                                continue
                            message = _parse_message(bytes(raw))
                            if message is None:
                                continue
                            kind = message["type"]
                            if kind == "ready":
                                ready = True
                                last_heartbeat = now
                            elif kind == "heartbeat":
                                last_heartbeat = now
                            elif kind == "clean_exit":
                                clean_exit = True
                            elif kind == "incident":
                                if incident_code is None:
                                    incident_code = str(message["code"])
                                    incident_component = str(message["component"])
                                    incident_host_state = str(message["host_state"])
                                    # The worker is already unwinding its fatal error path.
                                    # Give it the configured deadline to exit cleanly before
                                    # the supervisor sends SIGTERM and, if needed, SIGKILL.
                                    shutdown_deadline = now + policy.shutdown_timeout_seconds
                else:
                    # EOF is expected after child exit; poll() below classifies it.
                    pass

            return_code = process.poll()
            if return_code is not None:
                if clean_exit and incident_code is None:
                    return int(return_code)
                if incident_code is None:
                    incident_code = IncidentCode.UNEXPECTED_EXIT.value
                    incident_component = "worker"
                    incident_host_state = "UNKNOWN"
                cleanup_status = (
                    "complete" if clean_exit and return_code in {0, 2, 3, 130}
                    else "partial" if incident_code == IncidentCode.WATCHDOG.value
                    else "unknown"
                )
                break

            if incident_code is not None:
                if shutdown_deadline is None:
                    shutdown_deadline = now + policy.shutdown_timeout_seconds
                if now >= shutdown_deadline:
                    terminated_gracefully = _terminate_worker(
                        process, grace_seconds=min(0.5, policy.shutdown_timeout_seconds)
                    )
                    return_code = process.poll()
                    forced_termination = not terminated_gracefully
                    cleanup_status = (
                        "complete" if terminated_gracefully and clean_exit and return_code in {0, 2, 3, 130}
                        else "partial"
                    )
                    break
                continue

            if ready and now - last_heartbeat > policy.heartbeat_timeout_seconds:
                incident_code = IncidentCode.WATCHDOG.value
                incident_component = "worker"
                incident_host_state = "UNKNOWN"
                shutdown_deadline = now + policy.shutdown_timeout_seconds
                _signal_worker(process, signal.SIGTERM)
                continue

            if not ready and now - started_at > policy.startup_timeout_seconds:
                incident_code = IncidentCode.WATCHDOG.value
                incident_component = "worker.startup"
                incident_host_state = "STARTING"
                shutdown_deadline = now + policy.shutdown_timeout_seconds
                _signal_worker(process, signal.SIGTERM)

        incident = Incident.create(
            incident_code or IncidentCode.UNEXPECTED_EXIT,
            component=incident_component,
            host_state=incident_host_state,
            cleanup_status=(
                "partial" if forced_termination or cleanup_status == "partial"
                else "complete" if clean_exit and return_code in {0, 130}
                else cleanup_status
            ),
            worker_exit_code=return_code,
        )
        latched = latch.trip(incident)
        if latched:
            try:
                persist_incident(incident, policy.incident_dir)
            except OSError:
                # A diagnostic write failure must never suppress the emergency screen.
                pass
            try:
                (presenter or _present)(incident, policy)
            except Exception:
                # The presenter is a secondary safety surface; do not restart the worker.
                from hea.kpsp.screen import print_terminal_fallback
                try:
                    print_terminal_fallback(incident)
                except Exception:
                    pass
        return int(return_code if return_code not in {None, 0} else 1)
    except KeyboardInterrupt:
        _signal_worker(process, signal.SIGINT)
        try:
            process.wait(timeout=policy.shutdown_timeout_seconds)
        except subprocess.TimeoutExpired:
            _terminate_worker(process, grace_seconds=min(0.5, policy.shutdown_timeout_seconds))
        return 130
    finally:
        parent_channel.close()
        if process.poll() is None:
            _terminate_worker(process, grace_seconds=0.5)
