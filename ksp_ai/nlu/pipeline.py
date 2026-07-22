"""
pipeline.py
-----------
Orchestrates the hybrid NLU strategy:
  1. Run rule-based entity extraction + intent classification (fast, free,
     fully offline, and grounded to the dataset's real vocabulary).
  2. If intent confidence is high AND (entities were found OR the intent
     needs none), use the rule-based result directly.
  3. Otherwise, escalate to the LLM fallback for a structured re-parse.
  4. If the LLM fallback is unavailable (no API key) or also fails, fall
     back to asking a clarifying question rather than guessing.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

from data.data_loader import CrimeDataStore
from nlu.entities import extract_entities, ExtractedEntities
from nlu.intents import classify_intent, Intent, CONFIDENCE_THRESHOLD
from nlu import llm_fallback


@dataclass
class NLUResult:
    intent: Intent
    entities: ExtractedEntities
    source: str  # "rules" or "llm"
    llm_clarification_question: Optional[str] = None


def _reference_date(store: CrimeDataStore) -> date:
    """Anchor for relative date phrases. In production this is simply
    `date.today()`. Because this dataset ends in 2019, we anchor relative
    phrases ("last month", "this year") to the latest record date so demo
    conversations behave sensibly."""
    try:
        from sqlalchemy import text
        with store.engine.connect() as conn:
            res = conn.execute(text('SELECT MAX("Date_parsed") FROM crime_records'))
            latest = res.scalar()
            if latest:
                if isinstance(latest, str):
                    from datetime import datetime
                    return datetime.strptime(latest[:10], "%Y-%m-%d").date()
                if hasattr(latest, "date"):
                    return latest.date()
                return latest
    except Exception:
        pass
    return datetime.today().date()


def run_nlu(utterance: str, store: CrimeDataStore, memory) -> NLUResult:
    ref_date = _reference_date(store)
    has_context = memory.context.crime_type is not None or memory.context.police_station is not None

    intent_result = classify_intent(utterance, has_active_context=has_context)
    entities = extract_entities(utterance, store.vocab, ref_date)

    rule_result_usable = (
        intent_result.confidence >= CONFIDENCE_THRESHOLD and
        (entities.has_any() or intent_result.intent == Intent.REFINE_SEARCH
         or intent_result.intent in (Intent.CRIME_HOTSPOTS,))
    )

    if rule_result_usable:
        return NLUResult(intent=intent_result.intent, entities=entities, source="rules")

    # Escalate to LLM fallback for ambiguous / low-confidence utterances.
    llm_result = llm_fallback.parse_with_llm(
        utterance, memory.recent_context_text(), store.vocab)

    if llm_result is not None:
        merged_entities = ExtractedEntities(
            crime_type=llm_result.entities.get("crime_type") or entities.crime_type,
            police_station=llm_result.entities.get("police_station") or entities.police_station,
            year=llm_result.entities.get("year") or entities.year,
            date_from=_safe_date(llm_result.entities.get("date_from")) or entities.date_from,
            date_to=_safe_date(llm_result.entities.get("date_to")) or entities.date_to,
            place_text=llm_result.entities.get("place_text") or entities.place_text,
            case_id=entities.case_id,
            status_filter=entities.status_filter,
        )
        try:
            resolved_intent = Intent(llm_result.intent) if llm_result.intent else intent_result.intent
        except ValueError:
            resolved_intent = intent_result.intent

        return NLUResult(
            intent=resolved_intent,
            entities=merged_entities,
            source="llm",
            llm_clarification_question=(
                llm_result.clarification_question if llm_result.clarification_needed else None
            ),
        )

    # No LLM available / LLM failed -- return the rule-based best guess so
    # the clarification module can decide whether a question is needed.
    return NLUResult(intent=intent_result.intent, entities=entities, source="rules")


def _safe_date(value) -> Optional[date]:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None
