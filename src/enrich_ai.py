import json
import os
import time
import requests
from dotenv import load_dotenv
from src.db import get_pending_for_ai, mark_ai_enriched, mark_irrelevant, record_error
from src.logger import get_logger

load_dotenv()
logger = get_logger("enrich_ai")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
)

ALLOWED_LEVELS = {
    "fully automated": "Fully Automated",
    "no-code": "No-Code",
    "semi-automated": "Semi-Automated",
}


def call_gemini_with_retry(payload: dict, max_attempts: int = 3) -> dict:
    for attempt in range(1, max_attempts + 1):
        res = requests.post(GEMINI_URL, json=payload, timeout=30)
        if res.status_code == 429 or res.status_code >= 500:
            wait = 4 * (2 ** (attempt - 1))
            logger.warning(f"Gemini HTTP {res.status_code}, retrying in {wait}s...")
            time.sleep(wait)
            continue

        res.raise_for_status()
        raw_text = res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        if raw_text.startswith("```"):
            raw_text = raw_text.strip("`").replace("json", "", 1).strip()
        return json.loads(raw_text)

    raise RuntimeError("Gemini API failed after max retry attempts")


def run_ai_enrichment() -> int:
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY missing in .env")

    pending = get_pending_for_ai()
    logger.info(f"Tools pending AI enrichment: {len(pending)}")
    processed = 0

    for row in pending:
        tool_id = row["id"]
        name = row["asset_name"]
        context_text = row["detailed_description"] or row["one_line_hook"]

        prompt = f"""
Evaluate this AI tool for a B2B Real Estate, Architecture, Property Management, and Construction directory.
Return ONLY a JSON object with 3 keys:
1. "is_relevant": boolean (true ONLY if directly useful for real estate, construction, architecture, interior design, or property operations; false for general fiction writing, gaming, filmmaking, or unrelated dev tools).
2. "primary_use_case": Who uses it and for what (8-12 words max).
3. "automation_level": Choose strictly ONE from ["Fully Automated", "No-Code", "Semi-Automated"].

Tool Name: {name}
Description: {context_text}
"""
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }

        try:
            ai_data = call_gemini_with_retry(payload)
            is_relevant = ai_data.get("is_relevant")
            use_case = (ai_data.get("primary_use_case") or "").strip()
            raw_level = (ai_data.get("automation_level") or "").strip().lower()
            auto_level = ALLOWED_LEVELS.get(raw_level)

            if not isinstance(is_relevant, bool) or not use_case or not auto_level:
                raise ValueError(f"Invalid LLM schema output: {ai_data}")

            if not is_relevant:
                mark_irrelevant(tool_id, f"Off-topic: {use_case}")
                logger.info(f"Filtered IRRELEVANT [{name}] -> {use_case}")
                time.sleep(4)
                continue

            mark_ai_enriched(tool_id, use_case, auto_level)
            processed += 1
            logger.info(f"AI enriched [{name}] -> {auto_level} | {use_case}")
            time.sleep(4)

        except Exception as e:
            logger.error(f"AI enrichment failed [{name}]: {e}")
            record_error(tool_id, str(e))

    return processed