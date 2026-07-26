"""
entities.py
-----------
Rule-based entity extraction. This is the "fast path" of the hybrid NLU
strategy: regexes + fuzzy dictionary lookups against the dataset's real
vocabulary (police stations, crime types, years). It never invents an
entity value that doesn't exist in the dataset.

If extraction confidence is low (e.g. an unrecognized place name that fuzzy
matching can't confidently resolve), the caller (see nlu/pipeline.py) routes
the utterance to the LLM fallback instead of guessing.
"""

from __future__ import annotations

import re
import difflib
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

from data.data_loader import Vocabulary
from nlu.lexicon import CRIME_TYPE_SYNONYMS, STATION_MISSPELLINGS, RELATIVE_DATE_PHRASES

MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}

FUZZY_MATCH_CUTOFF = 0.75


@dataclass
class ExtractedEntities:
    crime_type: Optional[str] = None
    police_station: Optional[str] = None
    year: Optional[int] = None
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    place_text: Optional[str] = None
    case_id: Optional[str] = None
    status_filter: Optional[str] = None  # e.g. "solved" / "unsolved" -- flagged, not in dataset
    low_confidence_terms: list = field(default_factory=list)

    def as_filters(self) -> dict:
        return {
            "crime_type": self.crime_type,
            "police_station": self.police_station,
            "year": self.year,
            "date_from": self.date_from,
            "date_to": self.date_to,
            "place_contains": self.place_text,
            "case_id": self.case_id,
        }

    def has_any(self) -> bool:
        return any([self.crime_type, self.police_station, self.year,
                    self.date_from, self.date_to, self.place_text, self.case_id])

    def has_any_including_status(self) -> bool:
        return self.has_any() or bool(self.status_filter)


def _fuzzy_lookup(term: str, candidates: list[str]) -> Optional[str]:
    matches = difflib.get_close_matches(term.lower(),
                                         [c.lower() for c in candidates],
                                         n=1, cutoff=FUZZY_MATCH_CUTOFF)
    if not matches:
        return None
    for c in candidates:
        if c.lower() == matches[0]:
            return c
    return None


def extract_crime_type(text: str, vocab: Vocabulary) -> Optional[str]:
    text_l = text.lower()
    # 1. Synonym dictionary (handles "burglary" -> "Ordinary Theft" etc.)
    for phrase, canonical in sorted(CRIME_TYPE_SYNONYMS.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(phrase)}\b", text_l):
            return canonical
    # 2. Exact match against dataset vocabulary (case-insensitive)
    for t in vocab.crime_types:
        if re.search(rf"\b{re.escape(t.lower())}\b", text_l):
            return t
    # 3. Fuzzy match against dataset vocabulary as last resort
    for word in re.findall(r"[a-zA-Z]+", text_l):
        match = _fuzzy_lookup(word, vocab.crime_types)
        if match:
            return match
    return None


def extract_police_station(text: str, vocab: Vocabulary) -> tuple[Optional[str], list[str]]:
    text_l = text.lower()
    low_conf = []

    # 1. Known misspelling dictionary
    for wrong, right in STATION_MISSPELLINGS.items():
        if wrong in text_l:
            return right, low_conf

    # 2. Exact match
    for s in vocab.police_stations:
        if re.search(rf"\b{re.escape(s.lower())}\b", text_l):
            return s, low_conf

    # 3. Fuzzy match on n-grams (1-3 words) against station list
    words = re.findall(r"[a-zA-Z]+", text)
    for n in (3, 2, 1):
        for i in range(len(words) - n + 1):
            candidate = " ".join(words[i:i + n])
            match = _fuzzy_lookup(candidate, vocab.police_stations)
            if match:
                return match, low_conf

    return None, low_conf


def extract_year(text: str, vocab: Vocabulary) -> Optional[int]:
    for y in re.findall(r"\b(20\d{2})\b", text):
        y_int = int(y)
        if y_int in vocab.years:
            return y_int
    return None


def extract_case_id(text: str) -> Optional[str]:
    match = re.search(r"KSP/[A-Z]+/\d{4}/\d{5}", text, re.IGNORECASE)
    return match.group(0).upper() if match else None


def extract_status_filter(text: str) -> Optional[str]:
    text_l = text.lower()
    if "unsolved" in text_l or "pending" in text_l or "under investigation" in text_l:
        return "unsolved"
    if "solved" in text_l or "closed" in text_l:
        return "solved"
    return None


def _month_range(month_num: int, ref_year: int) -> tuple[date, date]:
    start = date(ref_year, month_num, 1)
    end_month = month_num % 12 + 1
    end_year = ref_year + (1 if month_num == 12 else 0)
    end = date(end_year, end_month, 1) - timedelta(days=1)
    return start, end


def extract_dates(text: str, vocab: Vocabulary, reference_date: date) -> tuple[Optional[date], Optional[date]]:
    """Resolves explicit months/years and simple relative phrases
    ("last month", "this year", "after January") into a date range.
    `reference_date` anchors relative phrases -- pass "today" in production,
    or the latest record date when demoing against a historical dataset."""
    text_l = text.lower()

    # Explicit month + optional year, e.g. "in July 2017" or "after January"
    month_match = re.search(
        r"\b(after|since|before|in|during)?\s*"
        r"(january|jan|february|feb|march|mar|april|apr|may|june|jun|july|jul|"
        r"august|aug|september|sep|sept|october|oct|november|nov|december|dec)\b"
        r"(?:\s+(20\d{2}))?", text_l)
    if month_match:
        qualifier, month_name, year_str = month_match.groups()
        month_num = MONTHS[month_name]
        year = int(year_str) if year_str else reference_date.year
        start, end = _month_range(month_num, year)
        if qualifier == "after":
            return end + timedelta(days=1), None
        if qualifier == "before":
            return None, start - timedelta(days=1)
        return start, end

    if "last month" in text_l:
        first_of_this_month = reference_date.replace(day=1)
        last_month_end = first_of_this_month - timedelta(days=1)
        return last_month_end.replace(day=1), last_month_end
    if "this month" in text_l:
        start = reference_date.replace(day=1)
        return start, reference_date
    if "last year" in text_l:
        y = reference_date.year - 1
        return date(y, 1, 1), date(y, 12, 31)
    if "this year" in text_l:
        return date(reference_date.year, 1, 1), reference_date

    return None, None


def extract_place_text(text: str) -> Optional[str]:
    """Free-text place/landmark mentions (e.g. street/cross names) that don't
    match the police-station vocabulary. Used as a substring filter on the
    'Place' column. Deliberately conservative: only fires on an explicit
    'near <X>' / 'at <X>' / 'on <X>' pattern to avoid false positives."""
    match = re.search(r"\b(?:near|at|on)\s+([A-Za-z0-9,\.\s]{4,40})", text)
    if match:
        return match.group(1).strip().rstrip(".,")
    return None


def extract_entities(text: str, vocab: Vocabulary, reference_date: date) -> ExtractedEntities:
    crime_type = extract_crime_type(text, vocab)
    station, low_conf = extract_police_station(text, vocab)
    year = extract_year(text, vocab)
    date_from, date_to = extract_dates(text, vocab, reference_date)
    place = extract_place_text(text) if not station else None
    case_id = extract_case_id(text)
    status = extract_status_filter(text)

    return ExtractedEntities(
        crime_type=crime_type,
        police_station=station,
        year=year,
        date_from=date_from,
        date_to=date_to,
        place_text=place,
        case_id=case_id,
        status_filter=status,
        low_confidence_terms=low_conf,
    )
