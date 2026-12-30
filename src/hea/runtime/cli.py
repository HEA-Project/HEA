"""Interactive local-only integrated HEA runtime command, KPSP-supervised."""
from __future__ import annotations

import argparse
import asyncio
from getpass import getpass
from pathlib import Path
import sys

from hea import __version__
from hea.core.config import ConfigurationError, KPSPConfig, load_config
from hea.core.terminal import sanitize_terminal_text
from hea.kpsp import KPSPSettings, run_supervised
from hea.kpsp.supervisor import KPSPSupervisorError
from hea.kpsp.worker import (
    finish_worker, is_worker_process, notify_worker_started, report_worker_incident,
    start_async_worker_heartbeat, stop_async_worker_heartbeat,
)
from hea.memory import EncryptedMemoryStore
from hea.runtime import HEARuntime, RuntimeErrorHEA


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="HEA integrated local runtime (text only)")
    parser.add_argument("--version", action="version", version=f"HEA {__version__}")
    parser.add_argument("--config", type=Path, default=Path("config/hea.toml"))
    parser.add_argument("--memory-db", type=Path, help="Optional encrypted local memory database")
    parser.add_argument(
        "--use-memory", action="store_true",
        help="Explicitly include eligible memory references in prompts (disabled by default)",
    )
    parser.add_argument(
        "--efes-style", action="store_true",
        help="Enable EFES presentation-only modulation for chat (default: off)",
    )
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


async def _read_console_line(prompt: str) -> str:
    """Read a cooked terminal line without blocking the event-loop heartbeat."""
    loop = asyncio.get_running_loop()
    try:
        descriptor = sys.stdin.fileno()
        future = loop.create_future()
        print(prompt, end="", flush=True)

        def on_readable() -> None:
            if future.done():
                return
            line = sys.stdin.readline()
            if line == "":
                future.set_exception(EOFError())
            else:
                future.set_result(line.rstrip("\r\n"))

        loop.add_reader(descriptor, on_readable)
        try:
            return await future
        finally:
            loop.remove_reader(descriptor)
    except (AttributeError, NotImplementedError, OSError, RuntimeError):
        return await asyncio.to_thread(input, prompt)


async def _run(args: argparse.Namespace) -> int:
    start_async_worker_heartbeat()
    config = load_config(args.config)
    if args.use_memory and args.memory_db is None:
        print("--use-memory requires --memory-db", file=sys.stderr)
        stop_async_worker_heartbeat()
        return 2
    memory = None
    runtime = None
    session = None
    try:
        if args.memory_db is not None:
            passphrase = await asyncio.to_thread(getpass, "Encrypted memory passphrase: ")
            memory = EncryptedMemoryStore.open(args.memory_db, passphrase)
        runtime = HEARuntime.with_local_llm(
            config,
            memory=memory,
            close_memory_on_stop=memory is not None,
        )
        await runtime.start()
        runtime.set_efes_chat_style(args.efes_style)
        session = runtime.new_chat_session()
        print("HEA local runtime ready. Commands: /clear, /efes on, /efes off, /exit.")
        print(f"EFES chat style: {'ON' if args.efes_style else 'OFF'} (presentation only).")
        while True:
            try:
                user_text = await _read_console_line("You> ")
            except EOFError:
                break
            if not user_text.strip():
                continue
            command = user_text.strip().lower()
            if command in {"/exit", "/quit"}:
                break
            if command == "/clear":
                await session.clear()
                print("Session history cleared.")
                continue
            if command in {"/efes on", "/efes off"}:
                enabled = command.endswith("on")
                runtime.set_efes_chat_style(enabled)
                print(f"EFES chat style: {'ON' if enabled else 'OFF'} (presentation only).")
                continue
            try:
                reply = await runtime.send_text(session, user_text, use_memory=args.use_memory)
            except Exception as exc:
                print(f"HEA error: {type(exc).__name__}: {sanitize_terminal_text(str(exc))}", file=sys.stderr)
                continue
            print(f"HEA> {sanitize_terminal_text(reply.content)}")
        return 0
    finally:
        if session is not None:
            await session.close()
        if runtime is not None:
            await runtime.stop()
        elif memory is not None:
            memory.close()
        stop_async_worker_heartbeat()


def main() -> int:
    args = _parser().parse_args()
    worker = is_worker_process()
    exit_code = 2
    if worker and not notify_worker_started(start_heartbeat=False):
        print("KPSP supervisor channel is unavailable; refusing to start HEA.", file=sys.stderr)
        return 78
    try:
        config = load_config(args.config)
        if not worker and config.kpsp.enabled:
            command = [sys.executable, "-m", "hea.runtime.cli", *sys.argv[1:]]
            return run_supervised(command, _supervisor_settings(config.kpsp))
        try:
            exit_code = asyncio.run(_run(args))
        except (ConfigurationError, RuntimeErrorHEA, OSError, ValueError) as exc:
            print(f"HEA runtime error: {exc}", file=sys.stderr)
            exit_code = 2
        except KeyboardInterrupt:
            exit_code = 130
        except Exception:
            if worker:
                report_worker_incident("KPSP-CORE-001", component="hea.runtime", host_state="FAILED")
            print("HEA runtime encountered an unexpected failure.", file=sys.stderr)
            exit_code = 1
        return exit_code
    except ConfigurationError as exc:
        print(f"HEA runtime error: {exc}", file=sys.stderr)
        exit_code = 2
        return exit_code
    except KPSPSupervisorError as exc:
        print(f"KPSP supervisor error: {exc}", file=sys.stderr)
        exit_code = 2
        return exit_code
    finally:
        if worker:
            finish_worker(clean=exit_code in {0, 2, 130})


if __name__ == "__main__":
    raise SystemExit(main())
