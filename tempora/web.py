"""Tempora web service — stamp and verify via HTTP."""

from __future__ import annotations

import hashlib
import os

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse

from .core import stamp, verify, hash_bytes
from .store import StampStore

app = FastAPI(
    title="Tempora",
    description="Prove anything existed at a specific time. One cent on Tempo.",
)


@app.get("/")
async def index():
    return {
        "service": "tempora",
        "description": "Prove anything existed at a specific time.",
        "endpoints": {
            "POST /stamp": "Upload a file or send text to stamp ($0.01)",
            "GET /verify/{hash}": "Check if a hash was stamped (free)",
            "GET /stamps": "List all stamps",
        },
        "cost": "$0.01 pathUSD per stamp",
        "chain": "Tempo mainnet (4217)",
    }


@app.post("/stamp")
async def stamp_endpoint(
    file: UploadFile | None = File(None),
    text: str | None = None,
):
    """Stamp a file or text. Costs $0.01 pathUSD."""
    if file:
        content = await file.read()
        filename = file.filename or "<upload>"
    elif text:
        content = text.encode()
        filename = "<text>"
    else:
        raise HTTPException(400, "Provide a file upload or text parameter")

    file_hash = hash_bytes(content)

    key = os.environ.get("TEMPORA_KEY", "")
    if not key:
        raise HTTPException(500, "TEMPORA_KEY not configured")

    try:
        record = await stamp(file_hash, key=key, filename=filename)
    except Exception as e:
        raise HTTPException(500, f"Stamp failed: {e}")

    return record.to_dict()


@app.get("/verify/{file_hash}")
async def verify_endpoint(file_hash: str):
    """Verify a hash was stamped. Free."""
    record = await verify(file_hash)
    if record:
        return {"verified": True, **record.to_dict()}
    return {"verified": False, "hash": file_hash}


@app.get("/stamps")
async def list_stamps():
    """List all recorded stamps."""
    store = StampStore()
    return {"stamps": [s.to_dict() for s in store.all()]}
