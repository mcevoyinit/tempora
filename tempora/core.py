"""Core stamping and verification logic."""

from __future__ import annotations

import hashlib
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pytempo import TempoTransaction
from pytempo.contracts.tip20 import TIP20
from pytempo.contracts.addresses import PATH_USD
from mpp.methods.tempo import TempoAccount

from .store import StampRecord, StampStore
from .submitter import TxSubmitter, TxReceipt, MAINNET_RPC


# Stamp cost: $0.01 pathUSD (6 decimals = 10000 base units)
STAMP_COST = 10_000
MAINNET_CHAIN_ID = 4217
TESTNET_CHAIN_ID = 42431
GAS_LIMIT = 500_000
MAX_FEE = 25_000_000_000
MAX_PRIORITY_FEE = 1_000_000_000


def hash_file(path: str) -> bytes:
    """SHA-256 hash of a file's contents. Returns 32 bytes."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.digest()


def hash_bytes(data: bytes) -> bytes:
    """SHA-256 hash of raw bytes. Returns 32 bytes."""
    return hashlib.sha256(data).digest()


def hash_git_commit() -> bytes:
    """SHA-256 hash of the current git HEAD commit hash."""
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    )
    commit = result.stdout.strip()
    return hashlib.sha256(commit.encode()).digest()


def get_git_commit() -> str:
    """Get current git HEAD commit hash."""
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    )
    return result.stdout.strip()


async def stamp(
    file_hash: bytes,
    *,
    key: str | None = None,
    rpc_url: str | None = None,
    chain_id: int | None = None,
    filename: str = "",
    store: StampStore | None = None,
) -> StampRecord:
    """Stamp a hash on Tempo. Costs $0.01 pathUSD.

    Args:
        file_hash: 32-byte SHA-256 hash to stamp.
        key: Private key (defaults to TEMPORA_KEY env var).
        rpc_url: RPC endpoint (defaults to TEMPORA_RPC or mainnet).
        chain_id: Chain ID (defaults to 4217 mainnet).
        filename: Optional filename for the record.
        store: StampStore to save the record (defaults to ~/.tempora/stamps.json).

    Returns:
        StampRecord with tx_hash, block, explorer_url.
    """
    private_key = key or os.environ.get("TEMPORA_KEY", "")
    if not private_key:
        raise ValueError("No key provided. Set TEMPORA_KEY or pass key=")

    rpc = rpc_url or os.environ.get("TEMPORA_RPC", MAINNET_RPC)
    cid = chain_id or (TESTNET_CHAIN_ID if "moderato" in rpc else MAINNET_CHAIN_ID)

    account = TempoAccount.from_key(private_key)
    submitter = TxSubmitter(account, rpc_url=rpc)

    # Build the stamp transaction: $0.01 pathUSD with file hash as memo
    tip20 = TIP20(PATH_USD)
    call = tip20.transfer_with_memo(
        to=account.address,  # pay self — the payment IS the proof
        amount=STAMP_COST,
        memo=file_hash,
    )

    tx = TempoTransaction(
        chain_id=cid,
        calls=(call,),
        gas_limit=GAS_LIMIT,
        max_fee_per_gas=MAX_FEE,
        max_priority_fee_per_gas=MAX_PRIORITY_FEE,
    )

    receipt = await submitter.sign_and_send(tx)

    if not receipt.success:
        raise RuntimeError(f"Stamp failed: {receipt.error or 'tx reverted'}")

    now = datetime.now(tz=timezone.utc).isoformat()
    record = StampRecord(
        file_hash=file_hash.hex(),
        tx_hash=receipt.tx_hash,
        block=receipt.block,
        timestamp=now,
        chain_id=cid,
        filename=filename,
        explorer_url=receipt.explorer_url,
    )

    store = store or StampStore()
    store.add(record)

    return record


async def verify(
    file_hash: bytes | str,
    *,
    store: StampStore | None = None,
    rpc_url: str | None = None,
) -> StampRecord | None:
    """Verify a file hash was stamped. Checks local index + on-chain confirmation.

    Args:
        file_hash: 32-byte hash or hex string.
        store: StampStore to check (defaults to ~/.tempora/stamps.json).
        rpc_url: RPC to verify the tx receipt still exists on-chain.

    Returns:
        StampRecord if found and verified, None otherwise.
    """
    if isinstance(file_hash, bytes):
        hex_hash = file_hash.hex()
    else:
        hex_hash = file_hash

    store = store or StampStore()
    record = store.get(hex_hash)

    if record is None:
        return None

    # Verify the tx still exists on-chain
    rpc = rpc_url or os.environ.get("TEMPORA_RPC", MAINNET_RPC)
    import httpx
    async with httpx.AsyncClient(timeout=15) as c:
        resp = await c.post(rpc, json={
            "jsonrpc": "2.0",
            "method": "eth_getTransactionReceipt",
            "params": [record.tx_hash],
            "id": 1,
        })
        data = resp.json()
        receipt = data.get("result")
        if receipt and int(receipt.get("status", "0x0"), 16) == 1:
            return record

    return None  # tx not found or reverted
