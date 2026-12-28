"""Command-line entry point for HEA."""

from __future__ import annotations
import argparse
import asyncio
import logging
import signal
import sys
from pathlib import Path

from hea import __version__
from hea.core.config import ConfigurationError, load_config
from hea.core.host import Host
from hea.core.logging import configure_logging
from hea.security.audit import HashChainAuditLog
from hea.llm import LlamaCppBackend, LlamaCppConfig, LLMError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="HEA deterministic host")
    parser.add_argument("--version", action="version", version=f"HEA {__version__}")
    parser.add_argument("--config", type=Path, default=Path("config/hea.toml"), help="Path to a TOML configuration file")
    parser.add_argument("--check", action="store_true", help="Validate configuration and exit")
    parser.add_argument("--llm-health", action="store_true", help="Check the configured local llama.cpp server")
    return parser


async def _run(config_path: Path) -> int:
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
    try:
        config = load_config(args.config)
        if args.check:
            print(f"Configuration valid: {args.config}")
            print(f"Host: {config.host.name}; event queue: {config.event_bus.queue_capacity}")
            print(f"LLM endpoint: {config.llm.base_url}; model alias: {config.llm.model}")
            return 0
        if args.llm_health:
            ready = asyncio.run(_check_llm(args.config))
            print("llama.cpp ready" if ready else "llama.cpp not ready")
            return 0 if ready else 3
        return asyncio.run(_run(args.config))
    except ConfigurationError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    except LLMError as exc:
        print(f"LLM error: {exc}", file=sys.stderr)
        return 3
    except KeyboardInterrupt:
        return 130
    except Exception:
        logging.getLogger("hea").exception("HEA startup/runtime error")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
