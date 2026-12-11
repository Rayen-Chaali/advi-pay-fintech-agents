"""Single Groq boundary. Send untrusted content separately from instructions."""

import json
import os
from functools import lru_cache

from database import log_event

DEFAULT_MODEL = "openai/gpt-oss-120b"


def llm_available() -> bool:
    return bool(os.getenv("GROQ_API_KEY"))


def model_name() -> str:
    return os.getenv("GROQ_MODEL", DEFAULT_MODEL)


@lru_cache(maxsize=1)
def _get_client():
    from groq import Groq

    return Groq(timeout=20.0, max_retries=1)


def _unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Duplicate JSON field")
        fields[key] = value
    return fields


def _parse_json(text: str) -> dict:
    if not isinstance(text, str) or len(text) > 16000:
        raise ValueError("Invalid model response")

    result = json.loads(text, object_pairs_hook=_unique_fields)
    if not isinstance(result, dict):
        raise ValueError("Expected a JSON object")
    json.dumps(result, allow_nan=False)
    return result


def call_llm_json(
    system_prompt: str, user_content: str, agent_name: str
) -> dict | None:
    if not llm_available():
        return None
    try:
        response = _get_client().chat.completions.create(
            model=model_name(),
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            response_format={"type": "json_object"},
            temperature=0.3,
            max_tokens=2000,
        )
        return _parse_json(response.choices[0].message.content)
    except Exception:
        log_event("LLM_ERROR")
        return None
