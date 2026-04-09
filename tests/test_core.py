"""Tests for Tempora core — hashing, stamping, verification."""

import hashlib
import os
import tempfile

import pytest

from tempora.core import hash_file, hash_bytes, STAMP_COST
from tempora.store import StampRecord, StampStore


class TestHashFile:
    def test_returns_32_bytes(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("hello world")
        result = hash_file(str(f))
        assert len(result) == 32

    def test_deterministic(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_text("same content")
        assert hash_file(str(f)) == hash_file(str(f))

    def test_different_content(self, tmp_path):
        f1 = tmp_path / "a.txt"
        f2 = tmp_path / "b.txt"
        f1.write_text("content a")
        f2.write_text("content b")
        assert hash_file(str(f1)) != hash_file(str(f2))

    def test_matches_hashlib(self, tmp_path):
        f = tmp_path / "test.txt"
        f.write_bytes(b"test data")
        expected = hashlib.sha256(b"test data").digest()
        assert hash_file(str(f)) == expected

    def test_empty_file(self, tmp_path):
        f = tmp_path / "empty.txt"
        f.write_bytes(b"")
        result = hash_file(str(f))
        assert len(result) == 32
        assert result == hashlib.sha256(b"").digest()

    def test_large_file(self, tmp_path):
        f = tmp_path / "large.bin"
        f.write_bytes(b"x" * 100_000)
        result = hash_file(str(f))
        assert len(result) == 32

    def test_binary_file(self, tmp_path):
        f = tmp_path / "binary.bin"
        f.write_bytes(bytes(range(256)))
        result = hash_file(str(f))
        assert len(result) == 32


class TestHashBytes:
    def test_returns_32_bytes(self):
        assert len(hash_bytes(b"test")) == 32

    def test_deterministic(self):
        assert hash_bytes(b"same") == hash_bytes(b"same")

    def test_different_data(self):
        assert hash_bytes(b"a") != hash_bytes(b"b")

    def test_matches_hashlib(self):
        assert hash_bytes(b"hello") == hashlib.sha256(b"hello").digest()

    def test_empty(self):
        assert hash_bytes(b"") == hashlib.sha256(b"").digest()


class TestStampRecord:
    def test_create(self):
        r = StampRecord(
            file_hash="abc123", tx_hash="0x456", block=100,
            timestamp="2026-04-09T00:00:00Z", chain_id=4217,
        )
        assert r.file_hash == "abc123"
        assert r.block == 100

    def test_to_dict(self):
        r = StampRecord(
            file_hash="abc", tx_hash="0x1", block=1,
            timestamp="t", chain_id=4217,
        )
        d = r.to_dict()
        assert d["file_hash"] == "abc"
        assert d["chain_id"] == 4217

    def test_from_dict(self):
        d = {"file_hash": "abc", "tx_hash": "0x1", "block": 1,
             "timestamp": "t", "chain_id": 4217}
        r = StampRecord.from_dict(d)
        assert r.file_hash == "abc"

    def test_roundtrip(self):
        r = StampRecord(
            file_hash="deadbeef", tx_hash="0xfeed", block=42,
            timestamp="2026-01-01", chain_id=42431,
            filename="test.pdf", explorer_url="https://example.com",
        )
        r2 = StampRecord.from_dict(r.to_dict())
        assert r2.file_hash == r.file_hash
        assert r2.filename == r.filename


class TestStampStore:
    def test_add_and_get(self, tmp_path):
        store = StampStore(str(tmp_path / "stamps.json"))
        record = StampRecord(
            file_hash="aaa", tx_hash="0x1", block=1,
            timestamp="t", chain_id=4217,
        )
        store.add(record)
        assert store.get("aaa") is not None
        assert store.get("aaa").tx_hash == "0x1"

    def test_persistence(self, tmp_path):
        path = str(tmp_path / "stamps.json")
        store1 = StampStore(path)
        store1.add(StampRecord(
            file_hash="bbb", tx_hash="0x2", block=2,
            timestamp="t", chain_id=4217,
        ))

        store2 = StampStore(path)  # reload from disk
        assert store2.get("bbb") is not None

    def test_multiple_stamps(self, tmp_path):
        store = StampStore(str(tmp_path / "stamps.json"))
        for i in range(5):
            store.add(StampRecord(
                file_hash=f"hash{i}", tx_hash=f"0x{i}", block=i,
                timestamp="t", chain_id=4217,
            ))
        assert len(store) == 5
        assert len(store.all()) == 5

    def test_get_missing(self, tmp_path):
        store = StampStore(str(tmp_path / "stamps.json"))
        assert store.get("nonexistent") is None

    def test_overwrite(self, tmp_path):
        store = StampStore(str(tmp_path / "stamps.json"))
        store.add(StampRecord(
            file_hash="same", tx_hash="0x1", block=1,
            timestamp="t1", chain_id=4217,
        ))
        store.add(StampRecord(
            file_hash="same", tx_hash="0x2", block=2,
            timestamp="t2", chain_id=4217,
        ))
        assert store.get("same").tx_hash == "0x2"
        assert len(store) == 1

    def test_empty_store(self, tmp_path):
        store = StampStore(str(tmp_path / "stamps.json"))
        assert len(store) == 0
        assert store.all() == []


class TestStampCost:
    def test_stamp_cost_is_one_cent(self):
        assert STAMP_COST == 10_000  # $0.01 at 6 decimals
