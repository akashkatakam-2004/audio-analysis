import json
import logging
import re
import threading
import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db, SessionLocal
from ..models import Call
import google.genai as genai

log = logging.getLogger("key")
settings = get_settings()

router = APIRouter(prefix="/api/key", tags=["key"])

# Session-scoped key storage
# In production, use Redis or similar; here we use a thread-safe dict
_key_store: dict[str, dict] = {}  # session_id -> {"key": str, "expires": timestamp, "job_id": str}
_key_lock = threading.Lock()


def get_session_id(request: Request) -> str:
    """Get a session ID based on the current session."""
    # Use a combination of client IP and a cookie-based session
    # For simplicity, use the request ID or a hash of connection info
    import uuid
    return str(uuid.uuid4())


def is_valid_key(key: str) -> bool:
    """Check if the key is valid by making a cheap Gemini API call."""
    try:
        client = genai.Client(api_key=key)
        # List models - this is a cheap operation
        client.models.list()
        return True
    except Exception as e:
        log.info(f"Key validation failed: {str(e)[:100]}")
        return False


@router.post("")
async def set_key(request: Request, db: Session = Depends(get_db)):
    """Set the Gemini API key for this session."""
    body = await request.json()
    key = body.get("key", "").strip()
    
    if not key:
        raise HTTPException(status_code=400, detail="Key is required")
    
    if not key.startswith("AIza"):
        raise HTTPException(status_code=400, detail="Invalid key format")
    
    # Validate the key with a cheap Gemini call
    if not is_valid_key(key):
        raise HTTPException(status_code=400, detail="Invalid key")
    
    session_id = get_session_id(request)
    
    # Store the key in memory
    with _key_lock:
        _key_store[session_id] = {
            "key": key,
            "expires": time.time() + 3600,  # 1 hour from now
            "job_id": None,
        }
    
    log.info(f"API key set for session {session_id}")
    return {"active": True, "masked": f"{key[:8]}...{key[-4:]}"}


@router.get("/status")
async def get_key_status(request: Request) -> dict:
    """Get the current key status (masked)."""
    session_id = get_session_id(request)
    
    with _key_lock:
        entry = _key_store.get(session_id)
    
    if entry and entry["expires"] > time.time():
        return {"active": True, "masked": f"{entry['key'][:8]}...{entry['key'][-4:]}"}
    
    # Clean up expired key
    with _key_lock:
        if session_id in _key_store:
            del _key_store[session_id]
    
    return {"active": False, "masked": ""}


@router.post("/delete")
async def delete_key(request: Request) -> dict:
    """Remove the API key for this session."""
    session_id = get_session_id(request)
    
    with _key_lock:
        if session_id in _key_store:
            del _key_store[session_id]
    
    return {"removed": True}


@router.post("/purge-expired")
async def purge_expired_keys():
    """Purge expired keys (called by scheduler)."""
    with _key_lock:
        now = time.time()
        to_remove = [sid for sid, entry in _key_store.items() if entry["expires"] < now]
        for sid in to_remove:
            del _key_store[sid]
    return {"purged": len(to_remove)}