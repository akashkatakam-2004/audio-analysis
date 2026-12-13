"""Gemini (Google GenAI) audio call analyzer adapter.

Sends a counselor-parent call recording to Gemini and expects a JSON response
with speaker-labelled segments, per-item results and a summary.

The contract matches the one used by evaluate.py and run_model.py.
"""

from __future__ import annotations

import json
import re
import time
import random
import shutil
import subprocess
import tempfile
from pathlib import Path

from google import genai
from google.genai import errors as google_errors
from google.genai import types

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


def _prepare_audio(path: Path) -> tuple[Path, str]:
    """Ensure audio is in a format Gemini can use.
    Gemini GenAI accepts mp3/wav directly via the client library.
    We convert to 16kHz mono wav with ffmpeg when available for best results.
    """
    suffix = path.suffix.lower().lstrip(".")
    audio_path = path

    if shutil.which("ffmpeg") is None or suffix == "wav":
        return audio_path, suffix or "wav"

    temp_dir = Path(tempfile.mkdtemp(prefix="counselor-gemini-"))
    out = temp_dir / "audio.wav"
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(audio_path), "-ac", "1", "-ar", "16000", "-vn", str(out)],
        check=True,
        capture_output=True,
    )
    return out, "wav"


def _build_part_from_audio(audio_path: Path) -> types.Part:
    """Create a Gemini Part from an audio file using inline_data."""
    audio_bytes = audio_path.read_bytes()
    ext = audio_path.suffix.lower()
    mime_type = "audio/wav"
    if ext == ".mp3":
        mime_type = "audio/mpeg"
    elif ext == ".m4a":
        mime_type = "audio/mp4"
    elif ext == ".flac":
        mime_type = "audio/flac"
    elif ext == ".ogg":
        mime_type = "audio/ogg"
    elif ext == ".amr":
        mime_type = "audio/amr"

    return types.Part(
        inline_data=types.Blob(mime_type=mime_type, data=audio_bytes)
    )


# Temporary error codes – Google Gemini returns these when overloaded
_TEMPORARY_ERROR_CODES = {429, 500, 502, 503, 504}

# Maximum retry attempts before giving up on this model
MAX_RETRIES = 6

# Fallback model list – tried in order if primary model fails
# Only gemini-2.5-flash is kept; all 1.5 and 2.0 models removed as they are retired by Google
FALLBACK_MODELS = ["gemini-2.5-flash"]


def _call_with_retry(
    fn,
    max_tries: int = MAX_RETRIES,
    retry_codes: set = _TEMPORARY_ERROR_CODES,
) -> any:
    """Call a function with exponential backoff retry on temporary errors.

    Args:
        fn: Function to call
        max_tries: Maximum number of attempts (default 6)
        retry_codes: Set of error codes that trigger a retry

    Returns:
        The function's return value if successful

    Raises:
        The last exception if all retries fail
    """
    last_exception: Exception | None = None

    for attempt in range(max_tries):
        try:
            return fn()
        except google_errors.APIError as e:
            # Extract the status code from the error
            code = None
            if hasattr(e, "code"):
                code = e.code
            elif hasattr(e, "status_code"):
                code = e.status_code
            # Also check the response body for code
            if code is None and e.response is not None:
                try:
                    body = json.loads(e.response.text)
                    code = body.get("code") or body.get("error", {}).get("code")
                except (json.JSONDecodeError, AttributeError):
                    pass

            if code not in retry_codes or attempt == max_tries - 1:
                # Not a retryable error, or we've exhausted retries
                raise

            # Exponential backoff with jitter: 1s, 2s, 4s, 8s, 16s, 32s
            # Cap at 60 seconds total wait
            wait_time = min(60, 2 ** attempt + random.random())
            time.sleep(wait_time)

            last_exception = e
            continue
        except Exception as e:
            # Non-APIError exceptions – don't retry unless it's a connection error
            if attempt == max_tries - 1:
                raise
            wait_time = min(30, 2 ** attempt)
            time.sleep(wait_time)
            last_exception = e
            continue

    # All retries exhausted
    if last_exception is not None:
        raise last_exception
    raise RuntimeError("Function call failed with no exception raised")


def analyze_gemini(call_id: str, checklist: list[dict], audio: Path | None) -> dict:
    """Analyze a call using Gemini and return the standard contract dict.

    Returns a dict with: segments, counselor_label, results, summary,
    call_id, provider.
    """
    settings = get_settings()

    if not settings.ai_api_key:
        raise RuntimeError("AI_API_KEY is not configured. Set it in backend/.env")

    if not settings.ai_model:
        raise RuntimeError("AI_MODEL is not configured. Set it in backend/.env")

    if audio is None or not Path(audio).exists():
        raise RuntimeError("No audio file attached to this call")

    # Prepare audio
    audio_path, audio_format = _prepare_audio(Path(audio))

    # Build the user content: checklist text + audio part
    checklist_text = json.dumps(
        [{"item": item["text"], "weight": item.get("weight", 1)} for item in checklist],
        ensure_ascii=False,
    )

    # Build the prompt
    user_prompt = (
        "Checklist items (JSON):\n" + checklist_text + "\n\nAnalyse the attached call."
    )

    # We'll try each model in order: primary first, then fallbacks
    # All models use the primary AI_API_KEY from .env (Google GenAI key)
    models_to_try = [settings.ai_model] + [m for m in FALLBACK_MODELS if m != settings.ai_model]

    last_exception: Exception | None = None

    for model_index, model_name in enumerate(models_to_try):
        api_key = settings.ai_api_key
        base_url = settings.ai_base_url

        try:
            # Create Gemini client with this model's key/config
            client = genai.Client(api_key=api_key)

            # Build the multimodal content
            audio_part = _build_part_from_audio(audio_path)
            contents = [SYSTEM_PROMPT, user_prompt, audio_part]

            # Define the inner function for retry logic
            def _make_call():
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                )
                return response

            # Call with retry logic
            try:
                response = _call_with_retry(_make_call, max_tries=MAX_RETRIES)
            except Exception as retry_err:
                last_exception = retry_err
                # If primary model (index 0) fails and we have fallbacks,
                # wait 15 seconds before trying the fallback (avoid spamming API on 429)
                if model_index == 0 and model_index < len(models_to_try) - 1:
                    time.sleep(15)
                # If this is the last model, re-raise
                if model_index == len(models_to_try) - 1:
                    break
                # Otherwise, try the next model
                continue

            # Parse the response
            content_text = response.text

            # Extract JSON from the response
            cleaned = content_text.strip()
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)

            start = cleaned.find("{")
            if start == -1:
                # No JSON found – this might be a non-JSON response or empty
                # If it's the last model, raise an error
                if model_index == len(models_to_try) - 1:
                    raise ValueError("model response has no JSON object")
                # Otherwise, try next model
                last_exception = ValueError("model response has no JSON object")
                continue

            result = json.JSONDecoder().raw_decode(cleaned[start:])[0]

            # Validate required keys
            for key in ("segments", "results", "summary"):
                if key not in result:
                    # If it's the last model, raise an error
                    if model_index == len(models_to_try) - 1:
                        raise ValueError(f"model response missing '{key}'")
                    # Otherwise, try next model
                    last_exception = ValueError(f"model response missing '{key}'")
                    continue

                # Found valid response – return it
                result["provider"] = f"gemini:{model_name}"
                result["call_id"] = call_id
                return result

        except Exception as e:
            last_exception = e
            # If this is the last model, break and re-raise
            if model_index == len(models_to_try) - 1:
                break
            # Otherwise, try the next model
            continue

    # All models failed – re-raise the last exception
    if last_exception is not None:
        raise last_exception

    # Fallback – should not reach here, but just in case
    raise RuntimeError("All Gemini models failed unexpectedly")