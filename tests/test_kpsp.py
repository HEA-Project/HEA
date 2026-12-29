from __future__ import annotations

import io
import json
import os
import select
import socket
import signal
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from hea.kpsp.incident import Incident, IncidentCode, IncidentLatch, persist_incident
from hea.kpsp.supervisor import KPSPSettings, _parse_message, run_supervised
from hea.kpsp.screen import show_incident_screen


def worker_command(source: str) -> list[str]:
    return [sys.executable, "-c", source]


def settings(directory: str, *, heartbeat_interval=0.1, heartbeat_timeout=0.3,
             startup_timeout=2.0, shutdown_timeout=0.3) -> KPSPSettings:
    return KPSPSettings(
        heartbeat_interval_seconds=heartbeat_interval,
        heartbeat_timeout_seconds=heartbeat_timeout,
        startup_timeout_seconds=startup_timeout,
        shutdown_timeout_seconds=shutdown_timeout,
        show_gui=False,
        incident_dir=directory,
    )


class KPSPIncidentTests(unittest.TestCase):
    def test_incident_is_bounded_and_uses_static_summary(self):
        incident = Incident.create(IncidentCode.CORE, component="hea.host", host_state="FAILED")
        record = incident.to_dict()
        self.assertEqual(record["code"], "KPSP-CORE-001")
        self.assertTrue(record["actions_blocked"])
        self.assertNotIn("traceback", str(record).lower())
        self.assertNotIn("secret", str(record).lower())
        self.assertEqual(record["cleanup"]["status"], "unknown")

    def test_latch_accepts_only_first_incident(self):
        latch = IncidentLatch()
        first = Incident.create(IncidentCode.CORE)
        second = Incident.create(IncidentCode.SECURITY)
        self.assertTrue(latch.trip(first))
        self.assertFalse(latch.trip(second))
        self.assertIs(latch.incident, first)

    def test_incident_persistence_is_atomic_and_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            incident = Incident.create(IncidentCode.UNEXPECTED_EXIT, component="worker")
            path = persist_incident(incident, Path(tmp) / "incidents")
            self.assertTrue(path.is_file())
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["incident_id"], incident.incident_id)
            self.assertEqual(saved["cleanup"]["status"], "unknown")

    def test_incident_rejects_unknown_code_and_bad_component(self):
        with self.assertRaises(ValueError):
            Incident.create("KPSP-UNKNOWN-999")
        with self.assertRaises(ValueError):
            Incident.create(IncidentCode.CORE, component="../home")

    def test_incident_rejects_custom_unredacted_summary(self):
        incident = Incident.create(IncidentCode.CORE)
        with self.assertRaises(ValueError):
            Incident(
                schema_version=incident.schema_version,
                incident_id=incident.incident_id,
                code=incident.code,
                severity=incident.severity,
                occurred_at=incident.occurred_at,
                component=incident.component,
                host_state=incident.host_state,
                summary="private prompt or traceback data",
                actions_blocked=True,
                cleanup_status=incident.cleanup_status,
            )

    def test_terminal_fallback_uses_local_assets_and_validated_fields(self):
        incident = Incident.create(
            IncidentCode.CORE, component="hea.host", host_state="FAILED"
        )
        output = io.StringIO()
        with patch("hea.kpsp.screen.sys.stderr", output):
            show_incident_screen(incident, show_gui=False)
        rendered = output.getvalue()
        self.assertIn("KPSP-CORE-001", rendered)
        self.assertIn(incident.incident_id, rendered)
        self.assertIn("HEA will not restart automatically", rendered)
        self.assertIn("Documentation QR", rendered)
        self.assertIn("█▀▀▀▀▀█", rendered)

    def test_kpsp_settings_validate_heartbeat_relationship(self):
        with self.assertRaises(ValueError):
            KPSPSettings(heartbeat_interval_seconds=2.0, heartbeat_timeout_seconds=3.0)


class KPSPSupervisorTests(unittest.TestCase):
    def test_runtime_cli_expected_validation_is_supervised(self):
        project_root = Path(__file__).parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "hea-runtime-kpsp.toml"
            incidents = Path(tmp) / "incidents"
            config.write_text("\n".join([
                "[security]",
                "audit_required = false",
                "[kpsp]",
                "enabled = true",
                "heartbeat_interval_seconds = 0.1",
                "heartbeat_timeout_seconds = 1.0",
                "startup_timeout_seconds = 3.0",
                "shutdown_timeout_seconds = 1.0",
                "show_gui = false",
                f'incident_dir = "{incidents}"',
                "",
            ]), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "hea.runtime.cli", "--use-memory", "--config", str(config)],
                cwd=project_root,
                capture_output=True,
                text=True,
                timeout=5,
                env=os.environ.copy(),
            )
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn("--use-memory requires --memory-db", result.stdout + result.stderr)
            self.assertEqual(list(incidents.glob("*.json")), [])

    def test_hea_cli_runs_under_supervisor_and_stops_cleanly(self):
        project_root = Path(__file__).parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "hea-kpsp.toml"
            incidents = Path(tmp) / "incidents"
            config.write_text("\n".join([
                "[host]",
                'name = "KPSP-CLI-Test"',
                "[security]",
                "audit_required = false",
                "[kpsp]",
                "enabled = true",
                "heartbeat_interval_seconds = 0.1",
                "heartbeat_timeout_seconds = 1.0",
                "startup_timeout_seconds = 3.0",
                "shutdown_timeout_seconds = 1.0",
                "show_gui = false",
                f'incident_dir = "{incidents}"',
                "",
            ]), encoding="utf-8")
            process = subprocess.Popen(
                [sys.executable, "-m", "hea", "--config", str(config)],
                cwd=project_root,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=os.environ.copy(),
            )
            ready = False
            deadline = time.monotonic() + 5.0
            captured = []
            while time.monotonic() < deadline and process.poll() is None:
                readable, _, _ = select.select([process.stderr], [], [], 0.1)
                if readable:
                    line = process.stderr.readline()
                    if line:
                        captured.append(line)
                        if "HEA ready" in line:
                            ready = True
                            break
            if not ready:
                process.kill()
                stdout, stderr = process.communicate(timeout=3)
                self.fail("hea CLI did not reach RUNNING under KPSP: " + "".join(captured) + stderr)
            process.send_signal(signal.SIGINT)
            stdout, stderr = process.communicate(timeout=5)
            self.assertEqual(process.returncode, 130, stdout + stderr)
            self.assertEqual(list(incidents.glob("*.json")), [])

    def test_ipc_parser_rejects_unknown_fields_and_unhashable_values(self):
        self.assertIsNone(_parse_message(b'{"type":"ready","extra":true}'))
        self.assertIsNone(_parse_message(b'{"type":"ready","type":"heartbeat"}'))
        self.assertIsNone(_parse_message(b'{"type":"incident","code":[],"component":"worker","host_state":"FAILED"}'))
        self.assertIsNone(_parse_message(b'{"type":"incident","code":"KPSP-MEM-001","component":"runtime.memory","host_state":"FAILED"}'))
        self.assertIsNone(_parse_message(b'{"type":"incident","code":"KPSP-CORE-001","component":"worker","host_state":[]}'))
        self.assertIsNone(_parse_message(b'{"type":"heartbeat"}' + b' ' * 3000))

    def test_worker_stops_when_supervisor_channel_is_lost(self):
        parent_channel, worker_channel = socket.socketpair()
        env = os.environ.copy()
        env["HEA_KPSP_IPC_FD"] = str(worker_channel.fileno())
        env["HEA_KPSP_HEARTBEAT_SECONDS"] = "0.1"
        script = "\n".join([
            "import asyncio, sys",
            "from hea.kpsp.worker import notify_worker_started, start_async_worker_heartbeat",
            "if not notify_worker_started(start_heartbeat=False): raise SystemExit(99)",
            "async def main():",
            "    start_async_worker_heartbeat()",
            "    await asyncio.sleep(10)",
            "try:",
            "    asyncio.run(main())",
            "except KeyboardInterrupt:",
            "    raise SystemExit(78)",
        ])
        process = subprocess.Popen(
            worker_command(script),
            env=env,
            pass_fds=(worker_channel.fileno(),),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        worker_channel.close()
        try:
            parent_channel.settimeout(2.0)
            ready_message = parent_channel.recv(1024)
            self.assertIn(b'"ready"', ready_message)
            parent_channel.close()
            stdout, stderr = process.communicate(timeout=3)
            self.assertEqual(process.returncode, 78, stdout + stderr)
        finally:
            parent_channel.close()
            if process.poll() is None:
                process.kill()
                process.wait(timeout=2)

    def test_memory_incident_is_not_promoted_to_global_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            seen = []
            script = (
                "from hea.kpsp.worker import notify_worker_started, report_worker_incident, finish_worker; "
                "notify_worker_started(start_heartbeat=False); "
                "report_worker_incident('KPSP-MEM-001', component='runtime.memory'); "
                "finish_worker(clean=True)"
            )
            result = run_supervised(
                worker_command(script),
                settings(tmp),
                presenter=lambda incident, policy: seen.append(incident),
            )
            self.assertEqual(result, 0)
            self.assertEqual(seen, [])
            self.assertEqual(list(Path(tmp).glob("*.json")), [])

    def test_event_loop_blocking_causes_watchdog_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            seen = []
            script = "\n".join([
                "import asyncio, time",
                "from hea.kpsp.worker import notify_worker_started, start_async_worker_heartbeat",
                "notify_worker_started(start_heartbeat=False)",
                "async def main():",
                "    start_async_worker_heartbeat()",
                "    try:",
                "        time.sleep(2.0)",
                "    except KeyboardInterrupt:",
                "        pass",
                "asyncio.run(main())",
            ])
            result = run_supervised(
                worker_command(script),
                settings(tmp, heartbeat_interval=0.1, heartbeat_timeout=0.3,
                         startup_timeout=2.0, shutdown_timeout=0.2),
                presenter=lambda incident, policy: seen.append(incident),
            )
            self.assertEqual(len(seen), 1)
            self.assertEqual(seen[0].code, IncidentCode.WATCHDOG.value)
            self.assertNotEqual(result, 0)

    def test_clean_worker_exit_does_not_create_incident(self):
        with tempfile.TemporaryDirectory() as tmp:
            seen = []
            script = (
                "from hea.kpsp.worker import notify_worker_started, finish_worker; "
                "notify_worker_started(); finish_worker(clean=True)"
            )
            result = run_supervised(
                worker_command(script),
                settings(tmp),
                presenter=lambda incident, policy: seen.append(incident),
            )
            self.assertEqual(result, 0)
            self.assertEqual(seen, [])
            self.assertEqual(list(Path(tmp).glob("*.json")), [])

    def test_reported_core_failure_is_latched_and_presented(self):
        with tempfile.TemporaryDirectory() as tmp:
            seen = []
            script = (
                "from hea.kpsp.worker import notify_worker_started, report_worker_incident, finish_worker; "
                "notify_worker_started(start_heartbeat=False); "
                "report_worker_incident('KPSP-CORE-001', component='hea.host', host_state='FAILED'); "
                "finish_worker(clean=False); raise SystemExit(1)"
            )
            result = run_supervised(
                worker_command(script),
                settings(tmp),
                presenter=lambda incident, policy: seen.append(incident),
            )
            self.assertEqual(result, 1)
            self.assertEqual(len(seen), 1)
            self.assertEqual(seen[0].code, IncidentCode.CORE.value)
            self.assertEqual(seen[0].summary, "A core HEA runtime component failed. HEA has stopped.")
            self.assertEqual(len(list(Path(tmp).glob("*.json"))), 1)

    def test_unexpected_worker_exit_is_recorded_and_presented(self):
        with tempfile.TemporaryDirectory() as tmp:
            seen = []
            script = (
                "from hea.kpsp.worker import notify_worker_started; "
                "notify_worker_started(start_heartbeat=False); raise SystemExit(7)"
            )
            result = run_supervised(
                worker_command(script),
                settings(tmp),
                presenter=lambda incident, policy: seen.append(incident),
            )
            self.assertEqual(result, 7)
            self.assertEqual(len(seen), 1)
            self.assertEqual(seen[0].code, IncidentCode.UNEXPECTED_EXIT.value)
            self.assertEqual(len(list(Path(tmp).glob("*.json"))), 1)

    def test_missing_heartbeat_contains_only_worker_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            seen = []
            script = (
                "import signal, time; "
                "from hea.kpsp.worker import notify_worker_started; "
                "notify_worker_started(start_heartbeat=False); "
                "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                "time.sleep(20)"
            )
            result = run_supervised(
                worker_command(script),
                settings(tmp, heartbeat_interval=0.1, heartbeat_timeout=0.25,
                         startup_timeout=2.0, shutdown_timeout=0.2),
                presenter=lambda incident, policy: seen.append(incident),
            )
            self.assertEqual(len(seen), 1)
            self.assertEqual(seen[0].code, IncidentCode.WATCHDOG.value)
            self.assertEqual(seen[0].cleanup_status, "partial")
            self.assertNotEqual(result, 0)


if __name__ == "__main__":
    unittest.main()
