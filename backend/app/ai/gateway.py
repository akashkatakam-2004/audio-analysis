"""Talk to the standalone GPU model gateway (model_server/).

Two modes:
- sync:  POST /analyze-call and wait for the report
- async: POST /jobs, then poll /jobs/{id}

The app is already asynchronous at the call level (upload -> batch -> report),
so sync is the default and keeps the provider simple.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import httpx

from ..config import get_settings


def analyze_gateway(call_id: str, checklist: list[dict], audio: Path | None) -> dict:
    settings = get_settings()
    if not settings.model_gateway_url:
        raise RuntimeError("MODEL_GATEWAY_URL is not configured")
    if audio is None or not Path(audio).exists():
        raise RuntimeError("No audio file attached to this call")

    base = settings.model_gateway_url.rstrip("/")
    headers = {}
    if settings.model_gateway_token:
        headers["Authorization"] = f"Bearer {settings.model_gateway_token}"
    form_data = {
        "call_id": call_id,
        "checklist": json.dumps(
            [{"item": item["text"], "weight": item.get("weight", 1)} for item in checklist],
            ensure_ascii=False,
        ),
    }

    with httpx.Client(timeout=settings.model_gateway_timeout) as client:
        with open(audio, "rb") as fh:
            files = {"audio": (Path(audio).name, fh, "application/octet-stream")}
            if settings.model_gateway_mode == "async":
                response = client.post(f"{base}/jobs", headers=headers, files=files, data=form_data)
                if response.status_code >= 400:
                    raise RuntimeError(f"gateway returned {response.status_code}: {response.text[:400]}")
                job_id = response.json()["job_id"]
                return _poll(client, base, headers, job_id, settings.model_gateway_timeout)

            response = client.post(f"{base}/analyze-call", headers=headers, files=files, data=form_data)

    if response.status_code >= 400:
        raise RuntimeError(f"gateway returned {response.status_code}: {response.text[:400]}")
    payload = response.json()
    report = payload.get("report")
    if not isinstance(report, dict):
        raise RuntimeError("gateway response has no report")
    for key in ("segments", "results", "summary"):
        if key not in report:
            raise RuntimeError(f"gateway report missing '{key}'")
    return report


def _poll(client: httpx.Client, base: str, headers: dict, job_id: str, timeout: int) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(f"{base}/jobs/{job_id}", headers=headers)
        if response.status_code >= 400:
            raise RuntimeError(f"gateway job lookup failed: {response.status_code}")
        job = response.json()
        if job.get("status") == "done":
            report = job.get("report")
            if not isinstance(report, dict):
                raise RuntimeError("gateway job has no report")
            return report
        if job.get("status") == "failed":
            raise RuntimeError(f"gateway job failed: {job.get('error')}")
        time.sleep(3)
    raise RuntimeError(f"gateway job {job_id} timed out after {timeout}s")
