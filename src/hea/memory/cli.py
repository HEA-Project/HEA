"""Interactive management commands for the encrypted memory database."""

from __future__ import annotations
import argparse
from getpass import getpass
from pathlib import Path
import sys

from .store import EncryptedMemoryStore, MemoryStoreError


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="HEA encrypted-memory manager")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="Create a new encrypted memory database")
    init.add_argument("--db", type=Path, default=Path.home() / ".local/share/hea/memory.sqlite3")
    verify = sub.add_parser("verify", help="Unlock and verify a memory database")
    verify.add_argument("--db", type=Path, default=Path.home() / ".local/share/hea/memory.sqlite3")
    backup = sub.add_parser("backup", help="Create an encrypted database backup")
    backup.add_argument("--db", type=Path, default=Path.home() / ".local/share/hea/memory.sqlite3")
    backup.add_argument("--output", type=Path, required=True)
    listing = sub.add_parser("list", help="List metadata of active records without printing content")
    listing.add_argument("--db", type=Path, default=Path.home() / ".local/share/hea/memory.sqlite3")
    return parser


def main() -> int:
    args = _parser().parse_args()
    try:
        if args.command == "init":
            first = getpass("New memory passphrase (minimum 12 characters): ")
            second = getpass("Confirm passphrase: ")
            if first != second:
                print("Passphrases do not match.", file=sys.stderr)
                return 2
            with EncryptedMemoryStore.create(args.db, first):
                pass
            print(f"Encrypted memory database initialized: {args.db.expanduser().absolute()}")
            return 0
        passphrase = getpass("Memory passphrase: ")
        with EncryptedMemoryStore.open(args.db, passphrase) as store:
            if args.command == "verify":
                print(f"Memory database unlocked; active records: {store.record_count}")
            elif args.command == "backup":
                path = store.backup(args.output)
                print(f"Encrypted backup created: {path}")
            elif args.command == "list":
                records = store.list_records(limit=1000)
                print(f"Active records: {len(records)}")
                for record in records:
                    print(f"{record.record_id} v{record.version} {record.kind.value} confidence={record.confidence:.2f}")
            return 0
    except (MemoryStoreError, ValueError, OSError) as exc:
        print(f"Memory error: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
