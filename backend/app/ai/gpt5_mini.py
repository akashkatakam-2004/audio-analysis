from __future__ import annotations

import json
import time
import random
import logging
from pathlib import Path

import httpx

from ..config import get_settings


class AIProviderError(RuntimeError):
    pass


def analyze_gpt5_mini(call_id: str, checklist: list[dict]) -> dict:
    """Analyze a call transcript using OpenAI gpt-5-mini model.
    
    Sends the transcript to gpt-5-mini via OpenAI-compatible API.
    Returns the JSON analysis with all 12 sections.
    """
    settings = get_settings()
    
    api_key = settings.second_api_key
    base_url = settings.second_base_url
    model = settings.second_model
    
    if not api_key:
        raise AIProviderError("OPENAI_API_KEY (second_api_key) not configured in .env")
    if not base_url:
        raise AIProviderError("second_base_url not configured in .env")
    
    # Build the system prompt from prompts/analysis_prompt.txt
    system_prompt = ""
    prompts_dir = Path(__file__).parent.parent.parent / "prompts"
    prompt_file = prompts_dir / "analysis_prompt.txt"
    if prompt_file.exists():
        with open(prompt_file, "r", encoding="utf-8") as f:
            system_prompt = f.read()
    
    # Build checklist text
    checklist_text = json.dumps(
        [{"item": item["text"], "weight": item.get("weight", 1)} for item in checklist],
        ensure_ascii=False,
    )
    
    # Replace {{CHECKLIST}} placeholder
    prompt = system_prompt.replace(
        "{{CHECKLIST: e.g. course details, fees, EMI/payment options, duration, batch timings, trainers, placements/results, certificates, demo/trial class, refund policy, admission deadline, next steps}}",
        checklist_text,
    )
    
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Analyze this counseling call using the checklist provided. Return ONLY a JSON object in the schema format, no markdown, no extra text."},
        ],
        "temperature": 0,
        "max_tokens": 12000,
    }
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    
    url = base_url.rstrip("/") + "/chat/completions"
    
    last_error = None
    for attempt in range(3):  # 3 retries for gpt-5-mini
        try:
            with httpx.Client(timeout=settings.ai_timeout_seconds) as client:
                response = client.post(url, headers=headers, json=payload)
                if response.status_code >= 400:
                    error_detail = response.text[:500]
                    raise RuntimeError(f"gpt-5-mini returned {response.status_code}: {error_detail}")
                content = response.json()["choices"][0]["message"]["content"]
        except Exception as e:
            last_error = e
            if attempt < 2:  # More retries available
                wait_time = 5 + random.uniform(0, 1)
                logging.getLogger("ai.provider").info(
                    f"gpt-5-mini attempt {attempt + 1} failed: {e}. Retrying in {wait_time:.1f}s..."
                )
                time.sleep(wait_time)
                continue
            raise AIProviderError(f"gpt-5-mini call failed after 3 attempts: {last_error}") from last_error
        
        # Parse the JSON response
        try:
            # Extract JSON from the response (remove potential markdown formatting)
            cleaned = content.strip()
            cleaned = cleaned.replace("```json", "").replace("```", "").strip()
            
            # Find the JSON object
            start = cleaned.find("{")
            if start == -1:
                raise ValueError("no JSON object in model response")
            
            # Track brace balance to find the complete JSON
            brace_count = 0
            end = start
            for i, ch in enumerate(cleaned[start:], start):
                if ch == "{":
                    brace_count += 1
                elif ch == "}":
                    brace_count -= 1
                    if brace_count == 0:
                        end = i + 1
                        break
            
            json_str = cleaned[start:end]
            result = json.loads(json_str)
            
            # Validate required top-level keys for the 12-section report
            required_keys = {
                "call_summary", "transcript", "outcome", "counselor_said", 
                "checklist_coverage", "missed_points", "parent_signals",
                "counselor_weak_points", "counselor_improvements", 
                "sales_increase_points", "next_best_action", "scores"
            }
            missing = required_keys - set(result.keys())
            if missing:
                # Add missing keys with defaults
                for key in missing:
                    if key == "transcript":
                        result[key] = []
                    elif key == "scores":
                        result[key] = {"opening": {"score": 1, "reason": ""}, 
                                      "needs_discovery": {"score": 1, "reason": ""},
                                      "product_explanation": {"score": 1, "reason": ""},
                                      "objection_handling": {"score": 1, "reason": ""},
                                      "closing": {"score": 1, "reason": ""},
                                      "tone_and_empathy": {"score": 1, "reason": ""}}
                    else:
                        result[key] = None
            
            return result
            
        except (json.JSONDecodeError, ValueError) as e:
            last_error = e
            if attempt < 2:
                wait_time = 5 + random.uniform(0, 1)
                logging.getLogger("ai.provider").info(
                    f"gpt-5-mini JSON parse failed, retry {attempt + 1}: {e}. Retrying in {wait_time:.1f}s..."
                )
                time.sleep(wait_time)
                continue
            raise AIProviderError(f"Failed to parse gpt-5-mini JSON after 3 attempts: {last_error}") from last_error
    
    raise AIProviderError("gpt-5-mini analysis failed after 3 attempts")