from __future__ import annotations

import logging
from pathlib import Path

import httpx
import time
import random

from ..config import get_settings
from .gemini import analyze_gemini
from .gpt5_mini import analyze_gpt5_mini


class AIProviderError(RuntimeError):
    pass


def analyze(call_id: str, checklist: list[dict], audio: Path | None = None) -> dict:
    """Return segments + per-item results + summary for one call."""
    settings = get_settings()
    
    if settings.ai_provider == "mock":
        from .mock import mock_analyze
        return mock_analyze(call_id, checklist)

    if settings.ai_provider == "qwen_omni":
        from .omni import analyze_omni
        return analyze_omni(call_id, checklist, audio)

    if settings.ai_provider == "gateway":
        from .gateway import analyze_gateway
        return analyze_gateway(call_id, checklist, audio)

    if settings.ai_provider == "gemini":
        return analyze_with_retry(
            analyze_gemini, call_id, checklist, settings, audio=audio, attempts=3, delay=5
        )

    if settings.ai_provider == "gpt5_mini":
        return analyze_with_retry(
            analyze_gpt5_mini, call_id, checklist, settings, audio=audio, attempts=3, delay=5
        )

    if settings.ai_provider != "modal":
        raise AIProviderError(f"Unknown AI_PROVIDER: {settings.ai_provider}")

    if not settings.modal_url:
        raise AIProviderError("MODAL_URL is not configured")
    if audio is None or not Path(audio).exists():
        raise AIProviderError("No audio file attached to this call")

    import json

    with httpx.Client(timeout=settings.ai_timeout_seconds) as client:
        with open(audio, "rb") as fh:
            response = client.post(
                settings.modal_url,
                headers={"Authorization": f"Bearer {settings.modal_token}"} if settings.modal_token else {},
                files={"audio": (Path(audio).name, fh, "application/octet-stream")},
                data={"call_id": call_id, "checklist": json.dumps(checklist)},
            )
    if response.status_code >= 400:
        raise AIProviderError(f"Modal returned {response.status_code}: {response.text[:500]}")
    payload = response.json()
    for key in ("segments", "results", "summary"):
        if key not in payload:
            raise AIProviderError(f"Modal response missing '{key}'")
    return payload


def analyze_with_retry(
    func, call_id: str, checklist: list[dict], settings, audio: any = None, attempts: int = 3, delay: int = 5
) -> dict:
    """Call an analysis model function with retry logic.
    
    Retries up to `attempts` times with `delay` seconds between attempts.
    Used for Gemini and gpt-5-mini APIs to handle 503 UNAVAILABLE errors.
    Passes `audio` to the analysis function so Gemini can process the audio file.
    """
    last_error = None
    
    for attempt in range(attempts):
        try:
            result = func(call_id, checklist, audio)
            return result
        except Exception as e:
            last_error = e
            if attempt < attempts - 1:
                # Wait before retrying
                wait_time = delay + random.uniform(0, 1)
                logging.getLogger("ai.provider").info(
                    f"Attempt {attempt + 1} failed for {settings.ai_provider}: {e}. "
                    f"Retrying in {wait_time:.1f} seconds..."
                )
                time.sleep(wait_time)
            else:
                # Last attempt failed
                logging.getLogger("ai.provider").error(
                    f"All {attempts} attempts failed for {settings.ai_provider}: {e}"
                )
    
    raise AIProviderError(
        f"Analysis model failed after {attempts} attempts. "
        f"Last error: {last_error}"
    )


def _call_analysis_model(settings, call_id: str, checklist: list[dict], transcript: str) -> dict:
    """Send transcript to the analysis model and return parsed JSON.
    
    Uses the system prompt from prompts/analysis_prompt.txt and the model configured in settings.
    Implements: one call per request, JSON parsing, schema validation, one retry on invalid JSON.
    """
    import json
    import re
    
    # Build the payload with the system prompt
    system_prompt = ""
    prompts_dir = Path(__file__).parent.parent.parent / "prompts"
    prompt_file = prompts_dir / "analysis_prompt.txt"
    if prompt_file.exists():
        with open(prompt_file, "r", encoding="utf-8") as f:
            system_prompt = f.read()
    
    # Replace {{CHECKLIST}} placeholder
    checklist_text = json.dumps(
        [{"item": item["text"], "weight": item.get("weight", 1)} for item in checklist],
        ensure_ascii=False,
    )
    prompt = system_prompt.replace(
        "{{CHECKLIST: e.g. course details, fees, EMI/payment options, duration, batch timings, trainers, placements/results, certificates, demo/trial class, refund policy, admission deadline, next steps}}",
        checklist_text,
    )
    
    # Determine which API to use
    api_key = settings.ai_api_key
    base_url = settings.ai_base_url
    model = settings.ai_model
    
    # If second API key is configured, use it
    if settings.second_api_key and not api_key:
        api_key = settings.second_api_key
        base_url = settings.second_base_url
        model = settings.second_model
    
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Transcript:\n{transcript}\n\nAnalyze this call using the checklist provided."},
        ],
        "temperature": 0,
        "max_tokens": 12000,
    }
    
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    
    url = base_url.rstrip("/") + "/chat/completions"
    
    last_error = None
    for attempt in range(2):  # Try up to 2 times
        try:
            with httpx.Client(timeout=settings.ai_timeout_seconds) as client:
                response = client.post(url, headers=headers, json=payload)
                if response.status_code == 400 and "modalities" in response.text:
                    # Retry without modalities if 400
                    payload_copy = dict(payload)
                    payload_copy.pop("modalities", None)
                    response = client.post(url, headers=headers, json=payload_copy)
                if response.status_code >= 400:
                    raise RuntimeError(f"model endpoint returned {response.status_code}: {response.text[:500]}")
                content = response.json()["choices"][0]["message"]["content"]
        except Exception as e:
            last_error = e
            if attempt == 0:
                continue
            raise RuntimeError(f"Analysis model call failed: {e}") from last_error
        
        # Parse the JSON response
        try:
            # Extract JSON from the response (remove potential markdown formatting)
            cleaned = content.strip()
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
            cleaned = re.sub(r"\s*```$", "", cleaned)
            
            start = cleaned.find("{")
            if start == -1:
                raise ValueError("no JSON object in model response")
            result = json.JSONDecoder().raw_decode(cleaned[start:])[0]
            
            # Validate required top-level keys
            required_keys = {"call_summary", "outcome", "counselor_said", "checklist_coverage", 
                           "missed_points", "parent_signals", "counselor_weak_points", 
                           "counselor_improvements", "sales_increase_points", "next_best_action", "scores"}
            missing = required_keys - set(result.keys())
            if missing:
                # Missing fields - return what we have, caller will handle
                raise ValueError(f"missing keys: {missing}")
            
            return result
        except (json.JSONDecodeError, ValueError) as e:
            if attempt == 0:
                # Retry once
                if last_error:
                    raise RuntimeError(f"Analysis JSON parse failed, retry failed: {last_error}") from last_error
                continue
            raise RuntimeError(f"Failed to parse analysis JSON: {e}") from last_error
    
    raise RuntimeError("Analysis model call failed after 2 attempts")