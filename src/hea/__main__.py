"""Command-line entry point for HEA, protected by the KPSP worker supervisor."""
from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import sys
from pathlib import Path

from hea import __version__
from hea.core.config import ConfigurationError, KPSPConfig, load_config
from hea.core.host import Host
from hea.core.logging import configure_logging
from hea.kpsp import KPSPSettings, run_supervised
from hea.kpsp.supervisor import KPSPSupervisorError
from hea.kpsp.worker import (
    finish_worker, is_worker_process, notify_worker_started, report_worker_incident,
    start_async_worker_heartbeat, stop_async_worker_heartbeat,
)
from hea.security.audit import HashChainAuditLog
from hea.llm import LlamaCppBackend, LlamaCppConfig, LLMError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="HEA deterministic host")
    parser.add_argument("--version", action="version", version=f"HEA {__version__}")
    parser.add_argument("--config", type=Path, default=Path("config/hea.toml"), help="Path to a TOML configuration file")
    parser.add_argument("--check", action="store_true", help="Validate configuration and exit")
    parser.add_argument("--llm-health", action="store_true", help="Check the configured local llama.cpp server")
    return parser


def _supervisor_settings(config: KPSPConfig) -> KPSPSettings:
    return KPSPSettings(
        enabled=config.enabled,
        heartbeat_interval_seconds=config.heartbeat_interval_seconds,
        heartbeat_timeout_seconds=config.heartbeat_timeout_seconds,
        startup_timeout_seconds=config.startup_timeout_seconds,
        shutdown_timeout_seconds=config.shutdown_timeout_seconds,
        show_gui=config.show_gui,
        incident_dir=config.incident_dir,
    )


async def _run(config_path: Path) -> int:
    start_async_worker_heartbeat()
    try:
        config = load_config(config_path)
        logger = configure_logging(config.logging.level, json_output=config.logging.json)
        stop_event = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, stop_event.set)
            except (NotImplementedError, RuntimeError):
                pass
        audit_log = HashChainAuditLog(config.security.audit_log_path) if config.security.audit_required else None
        host = Host(config, logger=logger, audit_log=audit_log)
        await host.start()
        logger.info("HEA ready; press Ctrl+C to stop", extra={"state": host.state.value})
        try:
            await stop_event.wait()
        finally:
            await host.stop()
        return 0
    finally:
        stop_async_worker_heartbeat()


async def _check_llm(config_path: Path) -> bool:
    config = load_config(config_path).llm
    backend = LlamaCppBackend(LlamaCppConfig(
        base_url=config.base_url,
        model=config.model,
        timeout_seconds=config.timeout_seconds,
        max_response_bytes=config.max_response_bytes,
    ))
    return await backend.health()


def main() -> int:
    args = _parser().parse_args()
    worker = is_worker_process()
    exit_code = 2
    if worker and not notify_worker_started(start_heartbeat=False):
        print("KPSP supervisor channel is unavailable; refusing to start HEA.", file=sys.stderr)
        return 78
    try:
        config = load_config(args.config)
        if args.check:
            print(f"Configuration valid: {args.config}")
            print(f"Host: {config.host.name}; event queue: {config.event_bus.queue_capacity}")
            print(f"LLM endpoint: {config.llm.base_url}; model alias: {config.llm.model}")
            exit_code = 0
            return exit_code
        if args.llm_health:
            ready = asyncio.run(_check_llm(args.config))
            print("llama.cpp ready" if ready else "llama.cpp not ready")
            exit_code = 0 if ready else 3
            return exit_code

        if not worker and config.kpsp.enabled:
            command = [sys.executable, "-m", "hea", *sys.argv[1:]]
            return run_supervised(command, _supervisor_settings(config.kpsp))

        try:
            exit_code = asyncio.run(_run(args.config))
        except (ConfigurationError, LLMError) as exc:
            print(f"HEA startup error: {exc}", file=sys.stderr)
            exit_code = 2
        except KeyboardInterrupt:
            exit_code = 130
        except Exception:
            if worker:
                report_worker_incident("KPSP-CORE-001", component="hea.host", host_state="FAILED")
            logging.getLogger("hea").exception("HEA startup/runtime error")
            exit_code = 1
        return exit_code
    except ConfigurationError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        exit_code = 2
        return exit_code
    except LLMError as exc:
        print(f"LLM error: {exc}", file=sys.stderr)
        exit_code = 3
        return exit_code
    except KPSPSupervisorError as exc:
        print(f"KPSP supervisor error: {exc}", file=sys.stderr)
        exit_code = 2
        return exit_code
    finally:
        if worker:
            finish_worker(clean=exit_code in {0, 2, 3, 130})


if __name__ == "__main__":
    raise SystemExit(main())
