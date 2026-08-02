"""
Thin wrapper around the Google Gemini model. Kept in one place and behind one
function so that swapping the backend is a one-file change, not a refactor.
Nothing else in this project imports `google.generativeai` directly.

Free tier (no credit card required):
  gemini-flash-latest  — available on free tier
  gemini-flash-lite-latest — lighter, also free

Get a free API key at: https://aistudio.google.com/apikey
"""

import json
import re

import google.generativeai as genai
from pydantic import BaseModel
from typing import Type, TypeVar

from . import config

T = TypeVar("T", bound=BaseModel)

genai.configure(api_key=config.GOOGLE_API_KEY)


def call_structured(system_prompt: str, user_prompt: str, schema: Type[T], tool_name: str) -> T:
    """
    Calls Gemini and forces a JSON response strictly matching `schema`.

    Strategy: embed the full JSON schema in the system prompt and ask the model
    to return ONLY a raw JSON object (no markdown, no explanation). This is
    the most reliable cross-model approach when response_schema support is
    incomplete for a given model alias.

    The `tool_name` parameter is kept for API compatibility with the rest of
    the codebase (mirrors the Anthropic tool-use interface) but is not used
    as a Gemini tool call — Gemini uses JSON mode instead.
    """
    json_schema = json.dumps(schema.model_json_schema(), indent=2)

    augmented_system = (
        f"{system_prompt}\n\n"
        "IMPORTANT — Output format:\n"
        "You MUST respond with a single raw JSON object (no markdown code fences, "
        "no explanation, no extra text before or after) that validates against "
        "this JSON Schema exactly. Every field listed in 'required' must be present.\n\n"
        f"Schema:\n{json_schema}"
    )

    model = genai.GenerativeModel(
        model_name=config.MODEL_NAME,
        system_instruction=augmented_system,
    )

    response = model.generate_content(
        user_prompt,
        generation_config=genai.GenerationConfig(
            response_mime_type="application/json",
        ),
    )

    raw = response.text.strip()

    # Strip accidental markdown fences (```json ... ```) if the model adds them
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)

    return schema.model_validate(json.loads(raw))
