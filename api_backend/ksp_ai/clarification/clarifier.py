"""
clarifier.py
------------
Decides whether the assistant has enough information to run a search, or
should instead ask a targeted clarifying question. Never lets the pipeline
proceed on an assumption -- if a required slot is missing, or an extracted
value is ambiguous, this module produces the question to ask.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from nlu.intents import Intent

# Minimum slot(s) required before a given intent can be executed against the
# data store. Intents not listed require no mandatory slot (e.g. hotspots
# can run over the whole dataset).
REQUIRED_SLOTS = {
    Intent.SEARCH_FIR: ["police_station_or_crime_type"],
    Intent.CRIME_ANALYTICS: ["police_station_or_crime_type"],
    # CRIME_TRENDS, like CRIME_HOTSPOTS, is meaningful over the whole
    # dataset -- it must NOT require a slot, otherwise a bare "show crime
    # trends" (e.g. the "Crime Trends over Time" suggested prompt, which
    # intentionally carries no filters) gets stuck asking a clarifying
    # question instead of ever showing a trend.
    Intent.COMPARE_STATS: ["police_station_or_crime_type"],
    # GENERATE_REPORT runs the exact same analytics() call as
    # CRIME_ANALYTICS, so it must require the same slot -- previously it
    # required nothing, letting "generate a report" silently dump
    # unfiltered dataset-wide analytics while the equivalent "show
    # analytics" request correctly asked for a filter first.
    Intent.GENERATE_REPORT: ["police_station_or_crime_type"],
    Intent.SUMMARIZE_FIR: ["case_reference"],
    # OFFICER_LOOKUP previously required a case_reference here, but
    # _execute() never uses the case_id anyway -- it always returns the
    # same fixed "not available" message. Asking the officer to first
    # supply/narrow to a case just to receive a canned reply that ignores
    # it was pointless friction, so this intent no longer requires a slot.
    Intent.FIND_SIMILAR: ["case_reference"],
}


@dataclass
class ClarificationResult:
    needs_clarification: bool
    question: Optional[str] = None


def _has_case_reference(context, memory) -> bool:
    return bool(context.case_id or memory.last_focused_case_id or
                (memory.last_results is not None and len(memory.last_results) == 1))


def check_clarification(intent: Intent, context, memory) -> ClarificationResult:
    required = REQUIRED_SLOTS.get(intent, [])

    if "police_station_or_crime_type" in required:
        # A case_id is a strictly more specific filter than
        # station+crime-type -- "find case KSP/SB/2016/00100" is a
        # complete, unambiguous query on its own. Previously this check
        # ignored context.case_id entirely, so giving an exact case number
        # still triggered "Which district or police station, and what type
        # of case, should I search for?" instead of just running the
        # lookup.
        if not context.police_station and not context.crime_type and not context.case_id:
            return ClarificationResult(
                True, "Which district or police station, and what type of case, "
                      "should I search for?")

    if "case_reference" in required:
        if not _has_case_reference(context, memory):
            return ClarificationResult(
                True, "Which FIR or case are you referring to? "
                      "Please provide a case number, or narrow the earlier "
                      "search to a single result first.")

    return ClarificationResult(False)


def check_ambiguous_station(low_confidence_terms: list, near_matches: list) -> ClarificationResult:
    """Used when fuzzy matching finds two plausible station names for the
    same typo -- ask instead of silently picking one."""
    if len(near_matches) >= 2:
        options = " or ".join(f'"{m}"' for m in near_matches[:2])
        return ClarificationResult(True, f"Did you mean {options}?")
    return ClarificationResult(False)


def check_unsupported_field(context) -> Optional[str]:
    """The dataset has no case-status (solved/unsolved), suspect, officer,
    vehicle-number, or evidence fields. Rather than silently ignoring a
    status/entity filter the officer mentioned, tell them plainly that the
    field isn't available in this data source -- this is the
    hallucination-prevention rule applied to *missing columns*, not just
    missing rows."""
    if context.status_filter:
        return ("Note: case status (solved/unsolved) is not available in the "
                "connected data source, so this filter was not applied.")
    return None