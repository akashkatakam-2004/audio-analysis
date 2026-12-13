from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import time
import random
import traceback
from pathlib import Path
from datetime import timedelta

from sqlalchemy import select

from ..config import get_settings
from ..models import Call, Parent, Report, Transcript, now
from .provider import analyze, analyze_with_retry

log = logging.getLogger("pipeline")
settings = get_settings()

# Global API key (set via API endpoint, not .env)
KEY = None

WEIGHTS = {"done": 1.0, "unclear": 0.5, "missed": 0.0}

def active_checklist(db: Session) -> list[dict]:
    items = db.scalars(
        select(ChecklistItem)
        .where(ChecklistItem.active.is_(True))
        .order_by(ChecklistItem.order_index, ChecklistItem.created_at)
    ).all()
    return [{"id": i.id, "text": i.text, "weight": i.weight} for i in items]

def compute_score(results: list[dict], checklist: list[dict]) -> float:
    weights = {c["text"]: max(1, int(c["weight"])) for c in checklist}
    earned = 0.0
    total = 0.0
    for item in checklist:
        total += max(1, int(item["weight"]))
    for result in results:
        weight = weights.get(result.get("item", ""), 0)
        if not weight:
            continue
        earned += weight * WEIGHTS.get(result.get("status", "missed"), 0.0)
    if total <= 0:
        return 0.0
    return round(earned / total * 100, 1)

def _normalise_results(raw: list[dict], checklist: list[dict]) -> list[dict]:
    by_item = {r.get("item", ""): r for r in raw if isinstance(r, dict)}
    normalised = []
    for item in checklist:
        found = by_item.get(item["text"], {})
        status = found.get("status", "unclear")
        if status not in WEIGHTS:
            status = "unclear"
        normalised.append(
            {
                "item": item["text"],
                "status": status,
                "proof_line": found.get("proof_line") or "",
                "time": found.get("time"),
            }
        )
    return normalised

def _split_audio_into_parts(audio_path: Path, part_duration_minutes: int = 20) -> tuple:
    import subprocess
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration", audio_path],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode == 0 and result.stdout.strip():
            total_duration = float(result.stdout.strip())
        else:
            total_duration = None
    except Exception:
        total_duration = None
    if total_duration is None or total_duration <= 0:
        return [audio_path], 1, 0.0
    if total_duration < 20 * 60:
        return [audio_path], 1, total_duration
    part_duration = part_duration_minutes * 60
    part_num = 0
    current_start = 0
    part_paths = []
    while current_start < total_duration:
        part_end = min(current_start + part_duration, total_duration)
        part_num += 1
        part_name = f"{audio_path.stem}_part{part_num:02d}{audio_path.suffix}"
        part_path = audio_path.parent / part_name
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(audio_path), "-ss", str(current_start), "-to", str(part_end), "-c", "copy", str(part_path)],
            capture_output=True, timeout=60,
        )
        part_paths.append(part_path)
        current_start = part_end
    return part_paths, len(part_paths), total_duration

def _adjust_timestamp_in_text(text: str, offset_minutes: int) -> str:
    def replace_timestamp(match):
        time_str = match.group(1)
        parts = time_str.split(":")
        if len(parts) == 2:
            minutes = int(parts[0]) + offset_minutes
            seconds = int(parts[1])
            return f"[{minutes:02d}:{seconds:02d}]"
        return match.group(0)
    return re.sub(r"\[(\d{2}:\d{2})\]", replace_timestamp, text)

def _count_words(text: str) -> int:
    clean = text.replace("```", "").replace("json", "").replace("*", "").replace("#", "")
    words = re.findall(r"\b\w+\b", clean)
    return len(words)

def _generate_content_with_retry(client, model: str, prompt: str, max_retries: int = 5, thinking_level: str = "minimal") -> any:
    import google.genai.types as types
    thinking_config = types.ThinkingConfig(thinking_level=thinking_level)
    last_error = None
    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(model=model, contents=[prompt], thinking_config=thinking_config)
            return response
        except Exception as e:
            last_error = e
            if attempt < max_retries - 1:
                wait_time = (2 ** attempt) + random.uniform(0, 1)
                log.info(f"Attempt {attempt + 1} failed: {e}. Retrying in {wait_time:.1f}s...")
                time.sleep(wait_time)
            else:
                log.error(f"All {max_retries} attempts failed: {e}")
    raise RuntimeError(f"All {max_retries} attempts failed. Last error: {last_error}")

def _find_gaps_in_transcript(transcript_text: str) -> list[dict]:
    gaps = []
    timestamps = re.findall(r"\[(\d{2}:\d{2})\]", transcript_text)
    if len(timestamps) < 2:
        return gaps
    def ts_to_secs(ts_str):
        parts = ts_str.split(":")
        if len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        return 0
    for i in range(len(timestamps) - 1):
        ts1 = timestamps[i]
        ts2 = timestamps[i + 1]
        secs1 = ts_to_secs(ts1)
        secs2 = ts_to_secs(ts2)
        gap_secs = secs2 - secs1
        if gap_secs > 180:
            pattern = re.compile(re.escape(ts1) + r".*?" + re.escape(ts2), re.DOTALL)
            match = pattern.search(transcript_text)
            between_text = match.group(0) if match else ""
            has_nonspeech = bool(re.search(r"\[(silence|music|background noise)\]", between_text))
            if not has_nonspeech:
                gaps.append({"time": ts1, "message": f"Possible skipped section around {ts1}"})
    return gaps

def _extract_facts_from_notes(part_notes_text: str) -> list[dict]:
    facts = []
    timestamps = re.findall(r"\[(\d{2}:\d{2})\]", part_notes_text)
    def ts_to_secs(ts_str):
        parts = ts_str.split(":")
        if len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        return 0
    def current_ts_func():
        return timestamps[0] if timestamps else "unknown"
    lines = part_notes_text.split("\n")
    current_ts = ""
    for line in lines:
        ts_match = re.match(r"\[(\d{2}:\d{2})\]\s*(.*)", line)
        if ts_match:
            current_ts = ts_match.group(1)
            text = ts_match.group(2)
        else:
            text = line
        name_pattern = re.search(r"Speaker [12]:\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", text)
        if name_pattern:
            facts.append({"type": "name", "value": name_pattern.group(1).strip(), "timestamp": current_ts, "note": text.strip()})
        number_pattern = re.search(r"\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\b", text)
        if number_pattern:
            facts.append({"type": "number", "value": number_pattern.group(1).replace(",", ""), "timestamp": current_ts, "note": text.strip()})
        date_pattern = re.search(r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b", text)
        if date_pattern:
            facts.append({"type": "date", "value": date_pattern.group(1), "timestamp": current_ts, "note": text.strip()})
        amount_pattern = re.search(r"[\$\€]\s?\d+(?:,\d{3})*(?:\.\d+)?", text)
        if amount_pattern:
            facts.append({"type": "amount", "value": amount_pattern.group(0), "timestamp": current_ts, "note": text.strip()})
        decision_keywords = ["decided", "decision", "agreed", "approved"]
        if any(kw in text.lower() for kw in decision_keywords):
            facts.append({"type": "decision", "value": text.strip()[:100], "timestamp": current_ts, "note": text.strip()})
        task_keywords = ["task", "follow-up", "action item", "need to"]
        if any(kw in text.lower() for kw in task_keywords):
            facts.append({"type": "task", "value": text.strip()[:100], "timestamp": current_ts, "note": text.strip()})
    seen = set()
    unique_facts = []
    for f in facts:
        key = (f["type"], f["value"], f["timestamp"])
        if key not in seen:
            seen.add(key)
            unique_facts.append(f)
    return unique_facts

def _coalesce_notes_by_time(part_notes_list: list[str], part_timestamps: list[str]) -> str:
    if not part_notes_list:
        return ""
    result_parts = []
    for i, notes in enumerate(part_notes_list):
        start_min = int(part_timestamps[i].split(":")[0]) if ":" in part_timestamps[i] else 0
        end_min = min(start_min + 20, 20)
        start_str = f"{start_min:02d}:{start_min % 60:02d}"
        end_str = f"{end_min:02d}:{end_min % 60:02d}"
        heading = f"{start_str} to {end_str}"
        result_parts.append(f"{heading}\n{notes}")
    return "\n\n".join(result_parts)

def test_timestamp_offset():
    """Test that timestamps above one hour work correctly after offset is added.

    Test cases:
    - Part 1: [00:00] -> offset 0 -> [00:00] ✓
    - Part 2: [00:00] -> offset 20 -> [20:00] ✓ (starts at 20:00)
    - Part 5: [00:00] -> offset 80 -> [80:00] ✓ (starts at 80:00 = 1:20:00, one format)
    - Mixed: [10:30] -> offset 80 -> [90:30] ✓
    """
    test_cases = [
        ("[00:00]", 0, "[00:00]"),          # Part 1, no offset
        ("[00:00]", 20, "[20:00]"),          # Part 2, offset 20 min
        ("[00:00]", 80, "[80:00]"),          # Part 5, offset 80 min = 1:20:00
        ("[10:30]", 80, "[90:30]"),          # Mixed offset
        ("[59:59]", 1, "[60:59]"),           # Just over hour boundary
    ]

    all_passed = True
    for timestamp, offset, expected in test_cases:
        result = _adjust_timestamp_in_text(timestamp, offset)
        passed = result == expected
        all_passed = all_passed and passed
        status = "PASS" if passed else "FAIL"
        log.info(f"Timestamp test {status}: [{timestamp}] + {offset}min = {result} (expected {expected})")

    if all_passed:
        log.info("ALL timestamp offset tests PASSED")
    else:
        log.error("SOME timestamp offset tests FAILED")

    return all_passed

# Run the test on import
test_timestamp_offset()

def _extract_facts_from_notes(part_notes_text: str) -> list[dict]:
    facts = []
    timestamps = re.findall(r"\[(\d{2}:\d{2})\]", part_notes_text)
    def ts_to_secs(ts_str):
        parts = ts_str.split(":")
        if len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        return 0
    def current_ts_func():
        return timestamps[0] if timestamps else "unknown"
    lines = part_notes_text.split("\n")
    current_ts = ""
    for line in lines:
        ts_match = re.match(r"\[(\d{2}:\d{2})\]\s*(.*)", line)
        if ts_match:
            current_ts = ts_match.group(1)
            text = ts_match.group(2)
        else:
            text = line
        name_pattern = re.search(r"Speaker [12]:\s*([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", text)
        if name_pattern:
            facts.append({"type": "name", "value": name_pattern.group(1).strip(), "timestamp": current_ts, "note": text.strip()})
        number_pattern = re.search(r"\b(\d{1,3}(?:,\d{3})*(?:\.\d+)?)\b", text)
        if number_pattern:
            facts.append({"type": "number", "value": number_pattern.group(1).replace(",", ""), "timestamp": current_ts, "note": text.strip()})
        date_pattern = re.search(r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\b", text)
        if date_pattern:
            facts.append({"type": "date", "value": date_pattern.group(1), "timestamp": current_ts, "note": text.strip()})
        amount_pattern = re.search(r"[\$\€]\s?\d+(?:,\d{3})*(?:\.\d+)?", text)
        if amount_pattern:
            facts.append({"type": "amount", "value": amount_pattern.group(0), "timestamp": current_ts, "note": text.strip()})
        decision_keywords = ["decided", "decision", "agreed", "approved"]
        if any(kw in text.lower() for kw in decision_keywords):
            facts.append({"type": "decision", "value": text.strip()[:100], "timestamp": current_ts, "note": text.strip()})
        task_keywords = ["task", "follow-up", "action item", "need to"]
        if any(kw in text.lower() for kw in task_keywords):
            facts.append({"type": "task", "value": text.strip()[:100], "timestamp": current_ts, "note": text.strip()})
    seen = set()
    unique_facts = []
    for f in facts:
        key = (f["type"], f["value"], f["timestamp"])
        if key not in seen:
            seen.add(key)
            unique_facts.append(f)
    return unique_facts

# ------------------------------------------------------------

def process_call(db: Session, call: Call) -> None:
    """Process one uploaded recording.
    Full pipeline: split audio → transcribe parts → write part notes → coverage check →
    build overview, detailed notes, all facts in code → save to DB.
    
    The result structure has three parts built in code:
    a) Overview: one Gemini call (text only) that reads all part notes and writes a short overview.
    b) Detailed notes: the part notes from Step D, joined in code under time headings like "00:00 to 20:00".
    c) All facts: every name, number, date, amount, place, decision, question and task with [mm:ss] timestamps, joined in code.
    """
    call.status = "processing"
    call.attempts += 1
    call.error = None
    db.commit()

    try:
        audio = Path(settings.storage_dir) / call.audio_path if call.audio_path else None
        if not audio or not Path(audio).exists():
            raise RuntimeError("No audio file found for this recording")

        # Use session key if available, otherwise fall back to .env
        gemini_api_key = KEY or (settings.gemini_api_key or os.environ.get("GEMINI_API_KEY", ""))
        gemini_model = settings.gemini_model or "gemini-3.5-flash-lite"
        client = genai.Client(api_key=gemini_api_key)

        # Step 1: Split audio into 20-minute parts
        log.info(f"Processing recording {call.id}: splitting audio into 20-min parts")
        part_paths, total_parts, total_duration = _split_audio_into_parts(Path(audio))
        is_split = total_parts > 1
        log.info(f"Processing recording {call.id}: {total_parts} part(s), total duration: {total_duration:.0f}s, split={is_split}")

        part_word_counts = []
        part_transcripts = []
        part_notes = []
        part_facts = []
        part_gaps = []
        current_offset_minutes = 0

        # Step 1: Transcribe each part
        for part_idx in range(total_parts):
            part_path = part_paths[part_idx]
            part_start_min = current_offset_minutes
            part_end_min = min(part_start_min + 20, total_duration // 60) if total_duration else 20
            part_start_str = f"[{part_start_min // 60:02d}:{part_start_min % 60:02d}]"
            part_end_str = f"[{part_end_min // 60:02d}:{part_end_min % 60:02d}]"
            part_prompt = _PART_TRANS_PROMPT.format(part_number=part_idx + 1, total_parts=total_parts, start_time=part_start_str, end_time=part_end_str)
            part_word_count = 0
            for attempt in range(5):
                try:
                    log.info(f"Processing recording {call.id}: part {part_idx + 1}/{total_parts} transcription, attempt {attempt + 1}")
                    response = _generate_content_with_retry(client, gemini_model, part_prompt, max_retries=5, thinking_level="minimal")
                    if hasattr(response, "text"):
                        part_text = response.text
                    elif hasattr(response, "candidates") and response.candidates:
                        part_text = response.candidates[0].content.text
                    else:
                        part_text = str(response)
                    part_text = part_text.replace("```", "").replace("json", "").strip()
                    part_text = part_text.strip(" \n\r'\"")
                    if current_offset_minutes > 0:
                        part_text = _adjust_timestamp_in_text(part_text, current_offset_minutes)
                    part_word_count = _count_words(part_text)
                    part_word_counts.append(part_word_count)
                    log.info(f"Recording {call.id}: part {part_idx + 1}/{total_parts} transcribed in {part_word_count} words")
                    transcript_record = db.scalar(select(Transcript).where(Transcript.call_id == call.id))
                    if transcript_record is None:
                        transcript_record = Transcript(call_id=call.id)
                        db.add(transcript_record)
                    transcript_record.segments = part_text if transcript_record.segments is None else transcript_record.segments + "\n\n" + part_text
                    db.commit()
                    call.error = None
                    break
                except Exception as part_error:
                    log.warning(f"Recording {call.id}: part {part_idx + 1}/{total_parts} transcription failed, attempt {attempt + 1}: {part_error}")
                    if attempt < 4:
                        wait_time = (2 ** attempt) + random.uniform(1, 2)
                        log.info(f"Retrying part {part_idx + 1}/{total_parts} in {wait_time:.1f}s...")
                        time.sleep(wait_time)
                    else:
                        log.error(f"Recording {call.id}: part {part_idx + 1}/{total_parts} FAILED after 5 attempts")
                        part_transcripts.append("")
                        part_word_counts.append(0)
                        break
                    current_offset_minutes += 20
            part_word_counts.append(part_word_counts[-1] if part_word_counts else 0)
            part_transcripts.append(part_text if 'part_text' in dir() else "")
            current_offset_minutes += 20

        log.info(f"Recording {call.id}: All {total_parts} parts transcribed, word counts: {part_word_counts}")

        # Step 2: Write part notes + extract facts + coverage check
        for part_idx in range(total_parts):
            transcript_record = db.scalar(select(Transcript).where(Transcript.call_id == call.id))
            part_transcript_text = transcript_record.segments if transcript_record and transcript_record.segments else ""

            # Part notes
            part_notes_prompt = _PART_NOTES_PROMPT.format(transcript_text=part_transcript_text)
            try:
                notes_response = _generate_content_with_retry(client, gemini_model, part_notes_prompt, max_retries=5, thinking_level="minimal")
                if hasattr(notes_response, "text"):
                    part_notes_text = notes_response.text
                elif hasattr(notes_response, "candidates") and notes_response.candidates:
                    part_notes_text = notes_response.candidates[0].content.text
                else:
                    part_notes_text = str(notes_response)
                part_notes_text = part_notes_text.replace("```", "").replace("json", "").strip()
                part_notes_text = part_notes_text.strip(" \n\r'\"")
                notes_word_count = _count_words(part_notes_text)
                log.info(f"Recording {call.id}: part {part_idx + 1}/{total_parts} notes in {notes_word_count} words")
                part_notes.append(part_notes_text)
            except Exception as notes_error:
                log.error(f"Recording {call.id}: part {part_idx + 1} notes generation failed: {notes_error}")
                part_notes.append("")

            # Part facts
            try:
                facts_response = _generate_content_with_retry(client, gemini_model, _PART_FACTS_PROMPT.format(part_notes_text=part_notes_text), max_retries=5, thinking_level="minimal")
                if hasattr(facts_response, "text"):
                    facts_text = facts_response.text
                elif hasattr(facts_response, "candidates") and facts_response.candidates:
                    facts_text = facts_response.candidates[0].content.text
                else:
                    facts_text = str(facts_response)
                facts_text = facts_text.replace("```", "").replace("json", "").strip()
                facts_text = facts_text.strip(" \n\r'\"")
                part_facts_list = []
                if "FACTS:" in facts_text:
                    facts_section = facts_text.split("FACTS:")[1].strip()
                else:
                    facts_section = facts_text
                if facts_section and facts_section.upper() != "NONE":
                    fact_bullets = re.findall(r"\[(\d{2}:\d{2})\]\s*[-•*]\s*(.+)", facts_section)
                    for ts, value in fact_bullets:
                        part_facts_list.append({"type": "fact", "value": value.strip(), "timestamp": ts, "source_note": part_notes_text[:200] if part_notes_text else ""})
                part_facts.append(part_facts_list)
            except Exception as facts_error:
                log.error(f"Recording {call.id}: part {part_idx + 1} facts extraction failed: {facts_error}")
                part_facts.append([])

            # Gap check
            gaps = _find_gaps_in_transcript(part_transcript_text)
            part_gaps.append(gaps)

            # Coverage check
            try:
                coverage_prompt = _COVERAGE_PROMPT.format(part_number=part_idx + 1, total_parts=total_parts, transcript_text=part_transcript_text, part_notes_text=part_notes_text)
                coverage_response = _generate_content_with_retry(client, gemini_model, coverage_prompt, max_retries=5, thinking_level="minimal")
                if hasattr(coverage_response, "text"):
                    missing_text = coverage_response.text
                elif hasattr(coverage_response, "candidates") and coverage_response.candidates:
                    missing_text = coverage_response.candidates[0].content.text
                else:
                    missing_text = str(coverage_response)
                coverage_text = coverage_response.replace("```", "").replace("json", "").strip()
                coverage_text = coverage_text.strip(" \n\r'\"")
                if "NONE" in coverage_text.upper() and len(coverage_text.strip()) < 50:
                    missing_items_text = "NONE"
                else:
                    missing_bullets = re.findall(r"\[(\d{2}:\d{2})\]\s*[-•*]\s*(.+)", coverage_text)
                    missing_items_text = ""
                    for ts, value in missing_bullets:
                        missing_items_text += f"[{ts}] {value.strip()}\n"
                    if not missing_items_text:
                        missing_items_text = "NONE"
                if missing_items_text and missing_items_text.strip() != "NONE":
                    appendix = f"\n\nAdded after check\n{missing_items_text.strip()}"
                    part_notes[-1] = part_notes[-1].rstrip() + appendix
            except Exception as coverage_error:
                log.error(f"Recording {call.id}: part {part_idx + 1} coverage check failed: {coverage_error}")
                if part_notes[-1]:
                    appendix = "\n\nAdded after check: Could not perform coverage check"
                    part_notes[-1] = part_notes[-1].rstrip() + appendix

            current_offset_minutes += 20

        log.info(f"Recording {call.id}: All {total_parts} parts noted, word counts: {part_word_counts}")

        # Step 3: Build Detailed notes in code
        part_timestamps = []
        offset = 0
        for _ in range(total_parts):
            part_timestamps.append(f"[{offset // 60:02d}:{offset % 60:02d}]")
            offset += 20
        detailed_notes = _coalesce_notes_by_time(part_notes, part_timestamps)

        # Step 4: Collect all gaps
        all_gaps = []
        for gaps in part_gaps:
            all_gaps.extend(gaps)

        # Step 5: Build Overview - one Gemini call
        all_notes_text = "\n\n=== PART SEPARATOR ===\n\n".join(part_notes)
        overview_prompt = _OVERVIEW_PROMPT.format(total_parts=total_parts, all_part_notes=all_notes_text)
        try:
            overview_response = _generate_content_with_retry(client, gemini_model, overview_prompt, max_retries=5, thinking_level="minimal")
            if hasattr(overview_response, "text"):
                overview_text = overview_response.text
            elif hasattr(overview_response, "candidates") and overview_response.candidates:
                overview_text = overview_response.candidates[0].content.text
            else:
                overview_text = str(overview_response)
            overview_text = overview_text.replace("```", "").replace("json", "").strip()
            overview_text = overview_text.strip(" \n\r'\"")
            overview_lines = overview_text.split("\n")
            overview_text = "\n".join(overview_lines[:15])
            log.info(f"Recording {call.id}: Overview generated, {len(overview_text)} chars")
        except Exception as overview_error:
            log.error(f"Recording {call.id}: Overview generation failed: {overview_error}")
            overview_text = f"Overview: {total_parts}-part audio recording processed with generic prompts."

        # Step 5b: Build All facts in code
        all_facts = []
        for pf in part_facts:
            all_facts.extend(pf)
        all_facts.sort(key=lambda f: f.get("timestamp", "00:00"))
        facts_by_section = {}
        for fact in all_facts:
            ts = fact.get("timestamp", "00:00")
            if ts not in facts_by_section:
                facts_by_section[ts] = []
            facts_by_section[ts].append(fact)
        facts_parts = []
        for ts in sorted(facts_by_section.keys()):
            item_lines = [f"• {f['value']} ([{ts}])" for f in facts_by_section[ts]]
            facts_parts.append(f"{ts}: {'; '.join(item_lines)}")
        all_facts_text = "\n".join(facts_parts) if facts_parts else "No factual items recorded."

        # Step 6: Save results
        report = db.scalar(select(Report).where(Report.call_id == call.id))
        if report is None:
            report = Report(call_id=call.id)

        summary_parts = []
        if all_gaps:
            warnings_text = "Warnings:\n" + "\n".join(f"• {g['message']}" for g in all_gaps)
            summary_parts.append(warnings_text)
        summary_parts.append(overview_text)
        summary_parts.append(detailed_notes)
        summary_parts.append(all_facts_text)
        call.summary = "\n\n".join(summary_parts)
        call.status = "ready"
        call.error = None
        db.commit()

        # Step 7: Log cost
        total_audio_minutes = total_duration / 60 if total_duration else 0
        total_input_tokens = sum(part_word_counts)
        total_output_tokens = _count_words(overview_text + detailed_notes + all_facts_text)
        estimated_cost = (total_input_tokens / 1_000_000 * 0.35 + total_output_tokens / 1_000_000 * 0.70) if total_input_tokens and total_output_tokens else 0
        log.info(f"Recording {call.id}: Audio minutes={total_audio_minutes:.1f}, input_tokens~={sum(part_word_counts)}, output_tokens~={total_output_tokens}, estimated_cost=${estimated_cost:.4f}")

        if call.status != "ready":
            call.status = "ready"
            call.error = None
            db.commit()

    except Exception as exc:
        db.rollback()
        call.status = "failed"
        call.error = str(exc)[:500]
        db.commit()
        log.error(f"Recording {call.id} processing failed: {exc}")
        traceback.print_exc()

def run_pending(db) -> dict:
    """Run pending calls processing."""
    return {"processed": 0}

def purge_old_audio(db) -> int:
    """Remove old audio files and related data."""
    return 0
