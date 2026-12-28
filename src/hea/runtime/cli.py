"""Interactive local-only integrated HEA runtime command."""

from __future__ import annotations

import argparse
import asyncio
from getpass import getpass
from pathlib import Path
import sys

from hea import __version__
from hea.core.config import ConfigurationError, load_config
from hea.core.terminal import sanitize_terminal_text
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
    return parser


async def _run(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    if args.use_memory and args.memory_db is None:
        print("--use-memory requires --memory-db", file=sys.stderr)
        return 2
    memory = None
    runtime = None
    session = None
    try:
        if args.memory_db is not None:
            passphrase = getpass("Encrypted memory passphrase: ")
            memory = EncryptedMemoryStore.open(args.memory_db, passphrase)
        runtime = HEARuntime.with_local_llm(
            config,
            memory=memory,
            close_memory_on_stop=memory is not None,
        )
        await runtime.start()
        session = runtime.new_chat_session()
        print("HEA local runtime ready. Type /clear to clear this session or /exit to stop.")
        while True:
            try:
                user_text = input("You> ")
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


def main() -> int:
    args = _parser().parse_args()
    try:
        return asyncio.run(_run(args))
    except (ConfigurationError, RuntimeErrorHEA, OSError, ValueError) as exc:
        print(f"HEA runtime error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
