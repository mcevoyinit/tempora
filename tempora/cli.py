"""Tempora CLI — one command, one cent, one proof."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from .core import hash_file, hash_bytes, hash_git_commit, get_git_commit, stamp, verify


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="tempora",
        description="Prove anything existed at a specific time. One cent on Tempo.",
    )
    sub = parser.add_subparsers(dest="command")

    # Default: stamp
    stamp_parser = sub.add_parser("stamp", help="Stamp a file or data")
    stamp_parser.add_argument("file", nargs="?", default=None, help="File to stamp (use - for stdin)")
    stamp_parser.add_argument("--git", action="store_true", help="Stamp current git commit")
    stamp_parser.add_argument("--json", action="store_true", dest="json_output", help="JSON output")
    stamp_parser.add_argument("--rpc", default=None, help="RPC URL")
    stamp_parser.add_argument("--key", default=None, help="Private key (or set TEMPORA_KEY)")

    # Verify
    verify_parser = sub.add_parser("verify", help="Verify a file was stamped")
    verify_parser.add_argument("file", nargs="?", default=None, help="File to verify (use - for stdin)")
    verify_parser.add_argument("--git", action="store_true", help="Verify current git commit")
    verify_parser.add_argument("--json", action="store_true", dest="json_output", help="JSON output")
    verify_parser.add_argument("--rpc", default=None, help="RPC URL")

    # List
    sub.add_parser("list", help="List all stamps")

    args = parser.parse_args()

    # If no subcommand, treat as stamp (file as first positional arg)
    if args.command is None:
        # Re-parse with stamp as default
        if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
            sys.argv.insert(1, "stamp")
            args = parser.parse_args()
        else:
            parser.print_help()
            return

    if args.command == "stamp":
        asyncio.run(_stamp(args))
    elif args.command == "verify":
        asyncio.run(_verify(args))
    elif args.command == "list":
        _list_stamps()


async def _stamp(args) -> None:
    # Get the hash
    if args.git:
        file_hash = hash_git_commit()
        filename = f"git:{get_git_commit()[:12]}"
    elif args.file == "-":
        data = sys.stdin.buffer.read()
        file_hash = hash_bytes(data)
        filename = "<stdin>"
    elif args.file:
        file_hash = hash_file(args.file)
        filename = args.file
    else:
        print("Error: provide a file, use --git, or pipe to stdin with -", file=sys.stderr)
        sys.exit(1)

    try:
        record = await stamp(
            file_hash,
            key=args.key,
            rpc_url=args.rpc,
            filename=filename,
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if args.json_output:
        print(json.dumps(record.to_dict(), indent=2))
    else:
        print(f"  Stamped:  {filename}")
        print(f"  Hash:     {record.file_hash}")
        print(f"  TX:       {record.tx_hash}")
        print(f"  Block:    {record.block}")
        print(f"  Cost:     $0.01 pathUSD")
        print(f"  Proof:    {record.explorer_url}")


async def _verify(args) -> None:
    if args.git:
        file_hash = hash_git_commit()
        filename = f"git:{get_git_commit()[:12]}"
    elif args.file == "-":
        data = sys.stdin.buffer.read()
        file_hash = hash_bytes(data)
        filename = "<stdin>"
    elif args.file:
        file_hash = hash_file(args.file)
        filename = args.file
    else:
        print("Error: provide a file, use --git, or pipe to stdin with -", file=sys.stderr)
        sys.exit(1)

    record = await verify(file_hash, rpc_url=args.rpc)

    if args.json_output:
        if record:
            print(json.dumps(record.to_dict(), indent=2))
        else:
            print(json.dumps({"verified": False, "hash": file_hash.hex()}))
        return

    if record:
        print(f"  Verified: {filename}")
        print(f"  Hash:     {record.file_hash}")
        print(f"  Stamped:  {record.timestamp}")
        print(f"  Block:    {record.block}")
        print(f"  Proof:    {record.explorer_url}")
    else:
        print(f"  Not found: {filename}")
        print(f"  Hash:     {file_hash.hex()}")
        print(f"  No stamp exists for this file.")


def _list_stamps() -> None:
    from .store import StampStore
    store = StampStore()
    stamps = store.all()
    if not stamps:
        print("  No stamps recorded.")
        return
    print(f"  {len(stamps)} stamp(s):\n")
    for s in stamps:
        name = s.filename or s.file_hash[:16] + "..."
        print(f"  {name}")
        print(f"    {s.timestamp}  block {s.block}")
        print(f"    {s.explorer_url}")
        print()


if __name__ == "__main__":
    main()
