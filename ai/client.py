"""Single module responsible for calling the Gemini API."""

import asyncio
import json
import logging

from google import genai
from google.genai import types

from config import GEMINI_API_KEY

logger = logging.getLogger(__name__)
MODEL_NAME = "gemini-2.5-flash"

_client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None


def _call_gemini_json(
    rules: str,
    contents: list | str,
    fields: dict,
) -> dict | None:
    if _client is None:
        logger.warning("GEMINI_API_KEY is not configured.")
        return None
    try:
        response = _client.models.generate_content(
            model=MODEL_NAME,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=rules,
                response_mime_type="application/json",
                response_json_schema=fields,
            ),
        )
        raw = response.text or ""
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        logger.exception("Gemini JSON request failed.")
        return None


async def ask_json(rules: str, data: str, fields: dict) -> dict | None:
    """Send a JSON-structured text prompt to Gemini. Return a dict or None on any error."""
    return await asyncio.to_thread(_call_gemini_json, rules, data, fields)


async def ask_json_media(
    rules: str,
    data: str,
    media_bytes: bytes,
    mime_type: str,
    fields: dict,
) -> dict | None:
    """Send media bytes (image/audio) with text prompt to Gemini and parse JSON."""
    part = types.Part.from_bytes(data=media_bytes, mime_type=mime_type)
    contents = [part, data] if data else [part]
    return await asyncio.to_thread(_call_gemini_json, rules, contents, fields)
