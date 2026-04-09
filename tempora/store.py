"""Local stamp index — maps file hashes to on-chain receipts."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any


DEFAULT_STORE = os.path.expanduser("~/.tempora/stamps.json")


@dataclass
class StampRecord:
    """A recorded proof-of-existence stamp."""

    file_hash: str       # SHA-256 hex
    tx_hash: str         # on-chain tx hash
    block: int           # block number
    timestamp: str       # ISO 8601
    chain_id: int        # 4217 (mainnet) or 42431 (testnet)
    filename: str = ""   # original filename (optional)
    explorer_url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> StampRecord:
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


class StampStore:
    """JSON file-backed stamp index."""

    def __init__(self, path: str = DEFAULT_STORE):
        self.path = Path(path)
        self._stamps: dict[str, StampRecord] = {}
        self._load()

    def _load(self) -> None:
        if self.path.exists():
            with open(self.path) as f:
                data = json.load(f)
            self._stamps = {k: StampRecord.from_dict(v) for k, v in data.items()}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w") as f:
            json.dump({k: v.to_dict() for k, v in self._stamps.items()}, f, indent=2)

    def add(self, record: StampRecord) -> None:
        self._stamps[record.file_hash] = record
        self._save()

    def get(self, file_hash: str) -> StampRecord | None:
        return self._stamps.get(file_hash)

    def all(self) -> list[StampRecord]:
        return list(self._stamps.values())

    def __len__(self) -> int:
        return len(self._stamps)
