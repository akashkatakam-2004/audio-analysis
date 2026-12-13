from __future__ import annotations

import logging
from pathlib import Path

import httpx

from ..config import get_settings

log = logging.getLogger("notify")
settings = get_settings()


def send_call_request(fcm_token: str | None, call_id: str, parent_name: str, phone: str) -> bool:
    """Ask the counselor's APK to place a call. No-op with a log line when FCM is unset."""
    if not fcm_token or not settings.fcm_server_key:
        log.info(
            "FCM not configured; call request %s for %s (%s) is queued for in-app polling",
            call_id,
            parent_name,
            phone,
        )
        return False
    try:
        response = httpx.post(
            "https://fcm.googleapis.com/fcm/send",
            headers={
                "Authorization": f"key={settings.fcm_server_key}",
                "Content-Type": "application/json",
            },
            json={
                "to": fcm_token,
                "priority": "high",
                "data": {
                    "type": "place_call",
                    "call_id": call_id,
                    "parent_name": parent_name,
                    "phone": phone,
                },
            },
            timeout=20,
        )
        response.raise_for_status()
        return True
    except Exception as exc:  # noqa: BLE001 - notification failure must not block the API
        log.warning("FCM send failed: %s", exc)
        return False
