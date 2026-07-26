"""
session.py
----------
Multi-turn conversation memory. Holds the "current search context" (slots
accumulated across turns) plus the last result set, so follow-ups like
"only Whitefield" or "sort by latest" resolve without the officer repeating
themselves.

Design: a single active `SearchContext` per conversation, replaced wholesale
only when the officer clearly starts a new, unrelated search (a fresh
SEARCH_FIR-style utterance that itself carries a new crime_type/intent).
Anything that looks like a refinement (short utterance, or REFINE_SEARCH
intent) merges into the existing context instead.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from typing import Optional

import pandas as pd


@dataclass
class SearchContext:
    intent: Optional[str] = None
    crime_type: Optional[str] = None
    police_station: Optional[str] = None
    year: Optional[int] = None
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    place_text: Optional[str] = None
    case_id: Optional[str] = None
    status_filter: Optional[str] = None
    sort: str = "latest"

    def merge(self, entities, intent: Optional[str] = None) -> "SearchContext":
        """Returns a NEW context with non-null fields from `entities`
        overlaid on top of this one. Existing slots are preserved unless
        explicitly overwritten -- this is what makes multi-turn narrowing work."""
        updated = replace(self)
        if intent:
            updated.intent = intent
        for field_name in ("crime_type", "police_station", "year", "date_from",
                           "date_to", "place_text", "case_id", "status_filter"):
            value = getattr(entities, field_name, None)
            if value is not None:
                setattr(updated, field_name, value)
        return updated

    def as_filters(self) -> dict:
        return {
            "crime_type": self.crime_type,
            "police_station": self.police_station,
            "year": self.year,
            "date_from": self.date_from,
            "date_to": self.date_to,
            "place_contains": self.place_text,
            "case_id": self.case_id,
            "sort": self.sort,
        }

    def describe(self) -> str:
        parts = []
        if self.case_id: parts.append(f"Case {self.case_id}")
        if self.crime_type: parts.append(self.crime_type)
        if self.police_station: parts.append(f"in {self.police_station}")
        if self.year: parts.append(f"({self.year})")
        if self.date_from or self.date_to: parts.append("within specified date range")
        if self.place_text: parts.append(f"near {self.place_text}")
        return " ".join(parts) if parts else "no filters set yet"


@dataclass
class ConversationMemory:
    """Owns everything the assistant needs to remember about one
    conversation: the active search context, the last result set (so
    "show the first FIR" / "summarize it" can resolve), and a short
    utterance history (useful for LLM-fallback context and audit logs)."""

    context: SearchContext = field(default_factory=SearchContext)
    last_results: Optional[pd.DataFrame] = None
    last_focused_case_id: Optional[str] = None
    history: list = field(default_factory=list)  # list of (speaker, text)

    def record(self, speaker: str, text: str) -> None:
        self.history.append((speaker, text))

    def recent_context_text(self, max_turns: int = 6) -> str:
        return "\n".join(f"{spk}: {txt}" for spk, txt in self.history[-max_turns:])

    def start_new_search(self, entities, intent: str) -> None:
        self.context = SearchContext().merge(entities, intent=intent)
        self.last_results = None
        self.last_focused_case_id = None

    def refine_search(self, entities) -> None:
        self.context = self.context.merge(entities)

    def clear_context(self) -> None:
        """Clears the active search filters (crime type, station, year,
        dates, place, case id, status) back to defaults, without touching
        conversation history -- unlike a full session reset, this keeps the
        chat transcript intact and is meant to back the officer-facing
        'reset filters' action."""
        self.context = SearchContext()
        self.last_results = None
        self.last_focused_case_id = None

    def set_results(self, df: pd.DataFrame) -> None:
        self.last_results = df

    def focus_case(self, case_id: str) -> None:
        self.last_focused_case_id = case_id