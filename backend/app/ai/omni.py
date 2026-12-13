"""Qwen3-Omni (or any OpenAI-compatible audio LLM) adapter.

Sends one call recording plus the checklist and expects a single JSON object back
with speaker-labelled segments, per-item results and a summary.

The exact contract is shared with research/evaluate.py and research/run_model.py.
"""

from __future__ import annotations

import base64
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import httpx

from ..config import get_settings

SYSTEM_PROMPT = """You are a call-quality analyst for a student counseling team.

You receive one phone call between a counselor and a parent. The call may mix
Telugu, Hindi and English. Do all of the following:

1. Transcribe the whole call. Write the transcript in ENGLISH only, translating
   Telugu/Hindi speech into natural English. Keep names and numbers unchanged.
2. Split it into speaker turns. Label each turn "counselor" or "parent".
   The counselor is the person who introduces the organization, asks the
   questions and explains the program. The parent answers about the student.
3. Check every checklist item. For each item return:
   - status: "done" (clearly covered), "missed" (clearly not covered) or
     "unclear" (mentioned but not enough to judge).
   - proof_line: an exact quote from your English transcript that proves the
     status. For "missed" write a short reason instead. Never invent quotes.
   - time: start time of that quote in whole seconds from the beginning.
4. Write a neutral summary of 3-5 sentences. Do not give advice.

Return ONLY a JSON object, no markdown, in exactly this shape:
{
  "segments": [
    {"start": 0, "end": 8, "speaker": "counselor", "text": "...", "language": "te"}
  ],
  "counselor_label": "counselor",
  "results": [
    {"item": "<checklist text exactly>", "status": "done", "proof_line": "...", "time": 12}
  ],
  "summary": "..."
}

Rules:
- The "item" value must exactly copy the checklist text you were given.
- Return one result per checklist item, in the same order.
- "language" is the spoken language of that segment: te, hi or en.
- Never mark an item "done" without a proof_line that appears in the transcript.
"""


def _extract_json(text: str) -> dict:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    if start == -1:
        raise ValueError("model response has no JSON object")
    return json.JSONDecoder().raw_decode(cleaned[start:])[0]


def _prepare_audio(path: Path) -> tuple[Path, str, str | None]:
    """Convert to 16 kHz mono wav with ffmpeg when available."""
    suffix = path.suffix.lower().lstrip(".")
    if shutil.which("ffmpeg") is None or suffix == "wav":
        return path, suffix or "wav", None
    temp_dir = tempfile.mkdtemp(prefix="counselor-audio-")
    out = Path(temp_dir) / "audio.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(path), "-ac", "1", "-ar", "16000", "-vn", str(out)],
        check=True,
        capture_output=True,
    )
    return out, "wav", temp_dir


def _build_messages(checklist: list[dict], audio_b64: str, audio_format: str) -> list[dict]:
    checklist_text = json.dumps(
        [{"item": item["text"], "weight": item.get("weight", 1)} for item in checklist],
        ensure_ascii=False,
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": "Checklist items (JSON):\n" + checklist_text + "\n\nAnalyse the attached call.",
                },
                {
                    "type": "input_audio",
                    "input_audio": {"data": audio_b64, "format": audio_format},
                },
            ],
        },
    ]


def analyze_omni(call_id: str, checklist: list[dict], audio: Path | None) -> dict:
    settings = get_settings()
    if not settings.ai_base_url:
        raise RuntimeError("AI_BASE_URL is not configured")
    if audio is None or not Path(audio).exists():
        raise RuntimeError("No audio file attached to this call")

    prepared, audio_format, temp_dir = _prepare_audio(Path(audio))
    try:
        audio_b64 = base64.b64encode(prepared.read_bytes()).decode()
        payload = {
            "model": settings.ai_model,
            "messages": _build_messages(checklist, audio_b64, audio_format),
            "temperature": 0,
            "max_tokens": 12000,
            "modalities": ["text"],
        }
        headers = {"Content-Type": "application/json"}
        if settings.ai_api_key:
            headers["Authorization"] = f"Bearer {settings.ai_api_key}"
        url = settings.ai_base_url.rstrip("/") + "/chat/completions"

        with httpx.Client(timeout=settings.ai_timeout_seconds) as client:
            response = client.post(url, headers=headers, json=payload)
            if response.status_code == 400 and "modalities" in response.text:
                payload.pop("modalities", None)
                response = client.post(url, headers=headers, json=payload)
        if response.status_code >= 400:
            raise RuntimeError(f"model endpoint returned {response.status_code}: {response.text[:500]}")

        content = response.json()["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        result = _extract_json(content)
        for key in ("segments", "results", "summary"):
            if key not in result:
                raise ValueError(f"model response missing '{key}'")
        result["provider"] = f"qwen_omni:{settings.ai_model}"
        result["call_id"] = call_id
        return result
    finally:
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)
