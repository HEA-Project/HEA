"""Private, bounded IPC used only by the KPSP child worker."""
from __future__ import annotations
import asyncio
import json
import os
import signal
import socket
from threading import Event, Lock, Thread, current_thread

_ALLOWED_CODES = {"KPSP-CORE-001"}
_ALLOWED_STATES = {"STOPPED", "STARTING", "RUNNING", "STOPPING", "FAILED", "UNKNOWN"}
_MAX_MESSAGE_BYTES = 2048
_channel: socket.socket | None = None
_send_lock = Lock()
_stop_heartbeat = Event()
_heartbeat_thread: Thread | None = None
_async_heartbeat_task: asyncio.Task | None = None
_started = False

def is_worker_process() -> bool:
    return "HEA_KPSP_IPC_FD" in os.environ

def _send(message: dict[str, object]) -> bool:
    if _channel is None:
        return False
    try:
        payload = (json.dumps(message, separators=(",", ":")) + "\n").encode("utf-8")
        if len(payload) > _MAX_MESSAGE_BYTES:
            return False
        with _send_lock:
            _channel.sendall(payload)
        return True
    except (OSError, ValueError):
        return False

def _heartbeat_loop(interval: float) -> None:
    while not _stop_heartbeat.wait(interval):
        if not _send({"type": "heartbeat"}):
            _terminate_if_supervisor_lost()
            return

def _handle_terminate(signum, frame) -> None:
    raise KeyboardInterrupt("KPSP supervisor requested a bounded worker shutdown")

def notify_worker_started(*, start_heartbeat: bool = True) -> bool:
    """Open the inherited private channel and announce readiness.

    A process marked as a KPSP worker must refuse to run when its supervisor
    channel cannot be established. An ordinary unsupervised Python process is
    unaffected.
    """
    global _channel, _heartbeat_thread, _started
    if _started:
        return True
    if not is_worker_process():
        return True
    try:
        descriptor = int(os.environ["HEA_KPSP_IPC_FD"])
        _channel = socket.socket(fileno=descriptor)
        _channel.settimeout(2.0)
    except (KeyError, ValueError, OSError):
        _channel = None
        return False
    _started = _send({"type": "ready"})
    if not _started:
        try:
            _channel.close()
        except OSError:
            pass
        _channel = None
        return False
    try:
        signal.signal(signal.SIGTERM, _handle_terminate)
    except (ValueError, OSError):
        pass
    if start_heartbeat:
        try:
            interval = float(os.environ.get("HEA_KPSP_HEARTBEAT_SECONDS", "2.0"))
        except ValueError:
            interval = 2.0
        interval = min(max(interval, 0.1), 30.0)
        _heartbeat_thread = Thread(
            target=_heartbeat_loop, args=(interval,), name="hea-kpsp-heartbeat", daemon=True
        )
        _heartbeat_thread.start()
    return True


def _terminate_if_supervisor_lost() -> None:
    """Fail closed if the supervisor socket disappears."""
    try:
        os.kill(os.getpid(), signal.SIGTERM)
    except OSError:
        pass


async def _async_heartbeat_loop(interval: float) -> None:
    while True:
        await asyncio.sleep(interval)
        if not _send({"type": "heartbeat"}):
            _terminate_if_supervisor_lost()
            return


def start_async_worker_heartbeat() -> None:
    """Tie the supervisor lease to event-loop progress, not a detached thread."""
    global _async_heartbeat_task
    if not _started or _async_heartbeat_task is not None:
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    try:
        interval = float(os.environ.get("HEA_KPSP_HEARTBEAT_SECONDS", "2.0"))
    except ValueError:
        interval = 2.0
    interval = min(max(interval, 0.1), 30.0)
    _async_heartbeat_task = loop.create_task(
        _async_heartbeat_loop(interval), name="hea-kpsp-async-heartbeat"
    )


def stop_async_worker_heartbeat() -> None:
    global _async_heartbeat_task
    task = _async_heartbeat_task
    _async_heartbeat_task = None
    if task is not None and not task.done():
        task.cancel()


def report_worker_incident(code: str, *, component: str = "runtime",
                           host_state: str = "UNKNOWN") -> None:
    """Report a global-stop code with bounded identifiers, never exception text.

    Only top-level core runtime failures are wired in this increment. Security,
    module, audit and memory codes remain catalogue entries until their own
    detector, local latch and containment policies are implemented.
    """
    if not isinstance(code, str) or code not in _ALLOWED_CODES:
        return
    if not isinstance(component, str) or not component or len(component) > 64:
        component = "runtime"
    if not all(ch.isalnum() or ch in "_.:-" for ch in component):
        component = "runtime"
    if not isinstance(host_state, str) or host_state not in _ALLOWED_STATES:
        host_state = "UNKNOWN"
    _send({"type": "incident", "code": code, "component": component, "host_state": host_state})

def finish_worker(*, clean: bool) -> None:
    """Stop heartbeats and send a clean-stop record when shutdown completed normally."""
    global _channel
    if not _started or _channel is None:
        return
    _stop_heartbeat.set()
    stop_async_worker_heartbeat()
    if _heartbeat_thread is not None and _heartbeat_thread is not current_thread():
        _heartbeat_thread.join(timeout=0.25)
    if clean:
        _send({"type": "clean_exit"})
    try:
        _channel.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    try:
        _channel.close()
    except OSError:
        pass
    _channel = None
