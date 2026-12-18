"""Centralized LLM client for Groq API interactions (fast open-model inference, api.groq.com).

This is the ONLY file in the project allowed to make LLM API calls or import the LLM SDK.
All agent stages requiring generative inference (e.g., Diagnose, Decide) MUST invoke `call_llm()`.

Provides:
  - Robust JSON response extraction and parsing.
  - Automatic single retry on malformed / non-JSON responses.
  - Graceful fallback returning structured `{"llm_error": True, "raw_response": ...}` without raising.
"""

import json
import os
import re
from typing import Any, Dict, Optional

# Load environment variables from .env if available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False


def _get_model_name() -> str:
    """Retrieve configured Groq model name from environment or fallback to default.

    The default below matches the model the submitted evaluation was produced
    against (see evaluation/results/eval_report.json and the README). If your
    Groq account doesn't have it, override via the GROQ_MODEL env var.
    """
    return os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b")


def _get_client() -> Optional[Any]:
    """Initialize and return an OpenAI-compatible client configured for Groq."""
    if not OPENAI_AVAILABLE:
        return None
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        return None
    try:
        return OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1")
    except Exception:
        return None


def _clean_and_parse_json(text: str) -> Optional[Dict[str, Any]]:
    """Clean markdown code block fences and attempt JSON decoding."""
    cleaned = text.strip()
    # Strip markdown fences if present (e.g. ```json ... ``` or ``` ...)
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
        cleaned = cleaned.strip()

    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return data
        return None
    except Exception:
        # Secondary attempt: find first { and last }
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group(0))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
        return None


def call_llm(
    system_prompt: str,
    user_prompt: str,
    expect_json: bool = True,
    max_retries: int = 1,
) -> Dict[str, Any]:
    """Execute a prompt against the configured Groq LLM and return structured results.

    Args:
        system_prompt: High-level instructions defining role, output schema, and constraints.
        user_prompt: Specific scenario data and task instructions.
        expect_json: Whether the caller expects a parsed JSON dictionary.
        max_retries: Number of retries permitted upon receiving malformed JSON (default: 1).

    Returns:
        A dictionary containing:
            - Parsed JSON object if successful.
            - `{"llm_error": True, "raw_response": <raw text>}` if parsing/API fails.
    """
    client = _get_client()
    model_name = _get_model_name()

    if client is None:
        return {
            "llm_error": True,
            "raw_response": "Groq API client not configured or GROQ_API_KEY missing.",
        }

    def _execute_api_call(prompt: str) -> Optional[str]:
        for attempt in range(3):
            try:
                response = client.chat.completions.create(
                    model=model_name,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.1,
                    response_format={"type": "json_object"} if expect_json else None,
                )
                return response.choices[0].message.content
            except Exception as e:
                error_str = str(e)
                if ("rate_limit" in error_str.lower() or "429" in error_str) and attempt < 2:
                    import time
                    time.sleep(1.5 * (attempt + 1))
                    continue
                return None
        return None

    # First attempt
    raw_response = _execute_api_call(user_prompt)
    if raw_response is None:
        return {
            "llm_error": True,
            "raw_response": "LLM API request failed or returned empty response.",
        }

    if not expect_json:
        return {"text": raw_response}

    parsed = _clean_and_parse_json(raw_response)
    if parsed is not None:
        return parsed

    # Retry once if requested and JSON was malformed
    if max_retries > 0:
        retry_prompt = (
            f"{user_prompt}\n\n"
            "Your previous response was not valid JSON. Return ONLY a JSON object, no markdown fences, no prose."
        )
        retry_raw = _execute_api_call(retry_prompt)
        if retry_raw is not None:
            retry_parsed = _clean_and_parse_json(retry_raw)
            if retry_parsed is not None:
                return retry_parsed
            return {"llm_error": True, "raw_response": retry_raw}

    return {"llm_error": True, "raw_response": raw_response}
