"""Interactive local text chat; no transcript persistence is performed."""

from __future__ import annotations

import argparse
import asyncio
from getpass import getpass
from pathlib import Path
import sys

from hea.core.config import load_config
from hea.core.terminal import sanitize_terminal_text
from hea.llm import LlamaCppBackend, LlamaCppConfig, LLMService
from hea.memory import EncryptedMemoryStore
from .engine import ChatEngine, ChatError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="HEA local text chat (session history stays in RAM)")
    parser.add_argument("--config", type=Path, default=Path("config/hea.toml"))
    parser.add_argument("--memory-db", type=Path, help="Encrypted memory database path")
    parser.add_argument("--use-memory", action="store_true", help="Explicitly include selected non-secret memory records")
    return parser


async def _chat(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    backend = LlamaCppBackend(LlamaCppConfig(
        base_url=config.llm.base_url,
        model=config.llm.model,
        timeout_seconds=config.llm.timeout_seconds,
        max_response_bytes=config.llm.max_response_bytes,
    ))
    if not await backend.health():
        print("llama.cpp is not ready. Start the local server and wait for /health.", file=sys.stderr)
        return 3

    memory_store = None
    try:
        if args.use_memory:
            if args.memory_db is None:
                print("--use-memory requires --memory-db PATH", file=sys.stderr)
                return 2
            passphrase = getpass("Memory passphrase: ")
            memory_store = EncryptedMemoryStore.open(args.memory_db, passphrase)
        elif args.memory_db is not None:
            print("Note: --memory-db is ignored unless --use-memory is set.")

        engine = ChatEngine(LLMService(backend), memory=memory_store)
        session = engine.new_session()
        print("HEA text chat ready. Commands: /clear, /exit. Transcript is RAM-only.")
        if args.use_memory:
            print("Explicit memory retrieval is ON for this session; SECRET records are excluded.")
        while True:
            try:
                line = await asyncio.to_thread(input, "You> ")
            except EOFError:
                break
            command = line.strip().casefold()
            if command in {"/exit", "/quit"}:
                break
            if command == "/clear":
                await session.clear()
                print("Session RAM history cleared.")
                continue
            if not line.strip():
                continue
            try:
                reply = await engine.send(session, line, use_memory=args.use_memory)
                print(f"HEA> {sanitize_terminal_text(reply.content)}")
            except ChatError as exc:
                print(f"Chat error: {sanitize_terminal_text(str(exc))}", file=sys.stderr)
    finally:
        if memory_store is not None:
            memory_store.close()
    print("Chat session ended; in-memory transcript discarded.")
    return 0


def main() -> int:
    args = _parser().parse_args()
    if args.use_memory and args.memory_db is None:
        _parser().error("--use-memory requires --memory-db PATH")
    try:
        return asyncio.run(_chat(args))
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"HEA chat could not start: {exc}", file=sys.stderr)
        return 3
    except KeyboardInterrupt:
        print("\nChat interrupted; session history discarded.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
