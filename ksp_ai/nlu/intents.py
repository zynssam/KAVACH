"""
intents.py
----------
Rule-based intent classifier. Returns an Intent enum plus a confidence
score. When confidence is below THRESHOLD, nlu/pipeline.py escalates to the
LLM fallback (see nlu/llm_fallback.py) instead of guessing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class Intent(str, Enum):
    SEARCH_FIR = "search_fir"
    SEARCH_SUSPECT = "search_suspect"
    SEARCH_OFFICER = "search_officer"
    SEARCH_VEHICLE = "search_vehicle"
    SEARCH_EVIDENCE = "search_evidence"
    CRIME_ANALYTICS = "crime_analytics"
    CRIME_TRENDS = "crime_trends"
    CRIME_HOTSPOTS = "crime_hotspots"
    SUMMARIZE_FIR = "summarize_fir"
    GENERATE_REPORT = "generate_report"
    COMPARE_STATS = "compare_crime_statistics"
    FIND_SIMILAR = "find_similar_cases"
    OFFICER_LOOKUP = "officer_lookup"
    MISSING_PERSON = "missing_person_search"
    WANTED_LOOKUP = "wanted_criminal_lookup"
    REFINE_SEARCH = "refine_search"          # a follow-up narrowing a prior search
    RESET_FILTERS = "reset_filters"          # explicit request to clear the active search context
    UNKNOWN = "unknown"


CONFIDENCE_THRESHOLD = 0.55

# Ordered rules: (regex, intent, confidence). Order matters -- more specific
# patterns are checked first.
_RULES: list[tuple[str, Intent, float]] = [
    (r"\b(reset|clear|remove)\b.*\b(active\s+)?(search\s+)?filters?\b", Intent.RESET_FILTERS, 0.95),
    (r"\bclear\b.*\bsearch\b|\breset\b.*\bsearch\b(?!\s+for)|\bstart\s+over\b", Intent.RESET_FILTERS, 0.9),
    (r"\bsummari[sz]e\b", Intent.SUMMARIZE_FIR, 0.9),
    (r"\bsimilar\s+cases?\b", Intent.FIND_SIMILAR, 0.9),
    (r"\bcompare\b.*\b(crime|statistics|stats|station)s?\b", Intent.COMPARE_STATS, 0.9),
    (r"\b(hotspots?|heat\s*maps?|heatmaps?)\b", Intent.CRIME_HOTSPOTS, 0.9),
    (r"\b(trends?|over\s+time|year[- ]on[- ]year|increase|decrease)\b", Intent.CRIME_TRENDS, 0.85),
    (r"\b(generate|create|export)\b.*\breport\b|\bpdf\b", Intent.GENERATE_REPORT, 0.85),
    (r"\bmissing\s+person\b", Intent.MISSING_PERSON, 0.9),
    (r"\bwanted\b", Intent.WANTED_LOOKUP, 0.9),
    (r"\bofficer\b.*\b(lookup|contact|detail|assigned|investigating)\b|\bwho\s+is\s+investigating\b", Intent.OFFICER_LOOKUP, 0.85),
    (r"\bvehicle\b|\bcar\b|\bbike\b|\btwo\s*wheeler\b|\bfour\s*wheeler\b", Intent.SEARCH_VEHICLE, 0.6),
    (r"\bevidence\b", Intent.SEARCH_EVIDENCE, 0.8),
    (r"\bsuspect\b", Intent.SEARCH_SUSPECT, 0.8),
    (r"\banaly(sis|tics)\b|\bstatistics\b|\bhow\s+many\b|\bcount\b", Intent.CRIME_ANALYTICS, 0.75),
    (r"\b(show|find|list|search|any)\b.*\b(case|fir|report|complaint|record)s?\b", Intent.SEARCH_FIR, 0.75),
    (r"\b(case|fir|report|complaint|record)s?\b.*\b(in|at|near|took\s+place)\b", Intent.SEARCH_FIR, 0.75),
    (r"\b(theft|robbery|murder|assault|rape|kidnap|snatching|burglary)\b", Intent.SEARCH_FIR, 0.6),
]

# Short follow-up utterances (no crime-type/intent keyword, just a filter
# value) are treated as refinements of the previous search rather than a
# fresh, ambiguous query. Conversation memory supplies the base intent.
_REFINEMENT_PATTERN = re.compile(
    r"^\s*(only|just|and|also|now|sort by|filter by)?\s*[\w\s]{2,30}\s*$", re.IGNORECASE)


@dataclass
class IntentResult:
    intent: Intent
    confidence: float


def classify_intent(text: str, has_active_context: bool = False) -> IntentResult:
    text_l = text.strip().lower()

    for pattern, intent, conf in _RULES:
        if re.search(pattern, text_l):
            return IntentResult(intent=intent, confidence=conf)

    word_count = len(text_l.split())
    if has_active_context and word_count <= 5 and _REFINEMENT_PATTERN.match(text_l):
        return IntentResult(intent=Intent.REFINE_SEARCH, confidence=0.8)

    return IntentResult(intent=Intent.UNKNOWN, confidence=0.2)