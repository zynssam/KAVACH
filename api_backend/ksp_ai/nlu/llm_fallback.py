"""
llm_fallback.py
----------------
LLM-backed fallback used ONLY when the rule-based layer (entities.py,
intents.py) reports low confidence or finds nothing. This keeps the system
fast, cheap, and fully offline-capable for the common case, while still
handling genuinely ambiguous phrasing intelligently.

The LLM is used strictly as a *classifier/parser* here -- it is asked to
return structured JSON describing intent + entities, constrained to the
dataset's real vocabulary (passed in the prompt). It is NEVER used to
answer the officer's question directly or to invent crime data; that
would violate the hallucination-prevention requirement. Actual answers are
always built from `CrimeDataStore.query()` results in query_engine/.

Requires the ANTHROPIC_API_KEY environment variable at deployment time.
If it isn't set (e.g. running this prototype offline), `is_available()`
returns False and the pipeline gracefully continues with rule-based
results only, asking a clarifying question if confidence is too low.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Optional

import urllib.request
import urllib.error

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
MODEL = "claude-sonnet-4-6"


@dataclass
class LLMParseResult:
    intent: Optional[str]
    entities: dict
    clarification_needed: bool
    clarification_question: Optional[str]
    raw: Optional[dict] = None


def is_available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def _build_system_prompt(vocab) -> str:
    return f"""You are the NLU parser for a police crime-database assistant.
Given one officer utterance and the prior conversation context, return ONLY
a JSON object (no markdown fences, no prose) with this exact shape:

{{
  "intent": "<one of: search_fir, crime_analytics, crime_trends, crime_hotspots,
             summarize_fir, generate_report, compare_crime_statistics,
             find_similar_cases, officer_lookup, missing_person_search,
             wanted_criminal_lookup, refine_search, unknown>",
  "entities": {{
    "crime_type": "<one of {vocab.crime_types} or null>",
    "police_station": "<one of {vocab.police_stations} or null>",
    "year": "<integer or null, one of {vocab.years}>",
    "date_from": "<YYYY-MM-DD or null>",
    "date_to": "<YYYY-MM-DD or null>",
    "place_text": "<free text landmark/area or null>"
  }},
  "clarification_needed": <true|false>,
  "clarification_question": "<a single, specific question if clarification_needed is true, else null>"
}}

Rules:
- Only ever choose crime_type and police_station values from the exact lists given above.
  Never invent a value that is not in those lists.
- If the utterance is genuinely ambiguous (e.g. could match two stations, or
  gives no usable filter), set clarification_needed to true and ask ONE precise question.
- Do not answer the officer's question yourself. Do not invent case data.
  Your only job is to classify intent and extract entities.
"""


def parse_with_llm(utterance: str, conversation_context: str, vocab) -> Optional[LLMParseResult]:
    if not is_available():
        return None

    api_key = os.environ["ANTHROPIC_API_KEY"]
    payload = {
        "model": MODEL,
        "max_tokens": 500,
        "system": _build_system_prompt(vocab),
        "messages": [
            {"role": "user", "content": f"Conversation so far:\n{conversation_context}\n\n"
                                         f"Latest officer utterance: \"{utterance}\""}
        ],
    }

    req = urllib.request.Request(
        ANTHROPIC_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError):
        return None

    text_blocks = [b["text"] for b in data.get("content", []) if b.get("type") == "text"]
    raw_text = "\n".join(text_blocks).strip()
    raw_text = raw_text.strip("`")
    if raw_text.lower().startswith("json"):
        raw_text = raw_text[4:].strip()

    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        return None

    return LLMParseResult(
        intent=parsed.get("intent"),
        entities=parsed.get("entities", {}),
        clarification_needed=bool(parsed.get("clarification_needed", False)),
        clarification_question=parsed.get("clarification_question"),
        raw=parsed,
    )
