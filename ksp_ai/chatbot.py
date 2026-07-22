"""
chatbot.py
----------
KSPChatbot: the single orchestration class a backend/frontend integrates
against. It exposes one method, `handle_turn(utterance) -> str`, and keeps
all conversation state internally via ConversationMemory.

Conversation flow per turn:
  1. NLU: classify intent + extract entities (rules, escalate to LLM if needed).
  2. Memory: merge into (or replace) the active search context.
  3. Clarification: if required slots are missing or ambiguous, ask instead
     of guessing.
  4. Query: run the resolved filters against CrimeDataStore via query_engine.
  5. Format: render a structured response (Summary / Key Findings /
     Important Details / Suggested Next Actions).
  6. Record turn in memory for the next follow-up.

This file intentionally contains no crime-data literals of its own --
every fact in every response traces back to CrimeDataStore.query().
"""

from __future__ import annotations

import os
import sys

# Ensure both the project root (so the sibling ``geo_intelligence`` package
# can be imported) and the ``ksp_ai`` directory itself (so the bare-module
# imports like ``from data.data_loader import …`` resolve, since ksp_ai is
# not a real Python package -- it has no ``__init__.py``) are on sys.path
# regardless of how the application is launched.
_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_KSP_AI_DIR = os.path.dirname(os.path.abspath(__file__))
for _p in (_PROJECT_ROOT, _KSP_AI_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data.data_loader import CrimeDataStore
from memory.session import ConversationMemory
from nlu.pipeline import run_nlu
from nlu.intents import Intent
from clarification import clarifier
from query_engine import query_engine as qe
from response import formatter, suggestions
from geo_intelligence.geo_intent import enrich_with_map_data


class KSPChatbot:
    def __init__(self, store: CrimeDataStore | None = None):
        self.store = store or CrimeDataStore()
        self.memory = ConversationMemory()

    def handle_turn(self, utterance: str) -> str:
        self.memory.record("officer", utterance)

        nlu_result = run_nlu(utterance, self.store, self.memory)
        intent = nlu_result.intent
        entities = nlu_result.entities

        # LLM fallback already decided clarification is needed -- honor it directly.
        if nlu_result.llm_clarification_question:
            reply = nlu_result.llm_clarification_question
            self.memory.record("assistant", reply)
            return reply

        # Intents that act on a case already established in context/memory
        # (rather than introducing a fresh set of search filters) must merge
        # into the existing context instead of wiping it -- otherwise asking
        # "find similar cases" right after "summarize <FIR>" would lose the
        # case reference it needs.
        CASE_REFERENCE_INTENTS = (Intent.SUMMARIZE_FIR, Intent.FIND_SIMILAR, Intent.OFFICER_LOOKUP)

        # Decide whether this turn starts a new search or refines the active one.
        is_refinement = (
            intent == Intent.REFINE_SEARCH or
            intent in CASE_REFERENCE_INTENTS or
            (entities.has_any() and self.memory.context.intent is not None and
             intent in (Intent.UNKNOWN,))
        )
        if is_refinement:
            if (intent == Intent.REFINE_SEARCH and
                    not entities.has_any_including_status() and
                    self.memory.context.intent is not None):
                reply = ("I did not recognize a crime type, police station, date, "
                         "or case number in that message. Could you rephrase it?")
                self.memory.record("assistant", reply)
                return reply
            self.memory.refine_search(entities)
            if intent != Intent.REFINE_SEARCH and intent != Intent.UNKNOWN:
                self.memory.context.intent = intent.value
            effective_intent = Intent(self.memory.context.intent) if self.memory.context.intent else intent
        elif intent == Intent.UNKNOWN and not entities.has_any():
            reply = ("I did not understand that request. Please specify a crime "
                     "type, police station, FIR/case number, or ask for analytics, "
                     "trends, or hotspots.")
            self.memory.record("assistant", reply)
            return reply
        else:
            self.memory.start_new_search(entities, intent.value)
            effective_intent = intent

        context = self.memory.context

        clar = clarifier.check_clarification(effective_intent, context, self.memory)
        if clar.needs_clarification:
            self.memory.record("assistant", clar.question)
            return clar.question

        unsupported_note = clarifier.check_unsupported_field(context)
        reply = self._execute(effective_intent, context, unsupported_note, utterance)

        self.memory.record("assistant", reply)
        return reply

    # ------------------------------------------------------------------
    def _execute(self, intent: Intent, context, unsupported_note, utterance: str = "") -> str:
        filters = context.as_filters()
        filters_desc = context.describe()

        if intent in (Intent.SEARCH_FIR, Intent.SEARCH_VEHICLE, Intent.SEARCH_SUSPECT,
                      Intent.SEARCH_EVIDENCE, Intent.MISSING_PERSON, Intent.WANTED_LOOKUP):
            result = qe.search(self.store, filters)
            self.memory.set_results(result.rows)
            if len(result.rows) == 1:
                self.memory.focus_case(result.rows.iloc[0]["Case_ID"])
            # Geo enrichment: only meaningful for the primary FIR search
            # where the user is going to be looking at a list of case
            # locations. The enrich helper is a no-op when the utterance
            # has no location intent or the result set is empty.
            self.memory.last_map_points = enrich_with_map_data(
                result.rows, utterance, self.memory.context
            )
            return formatter.format_search_results(result.rows, filters_desc, unsupported_note)

        if intent == Intent.CRIME_ANALYTICS:
            stats = qe.analytics(self.store, filters)
            return formatter.format_analytics(stats, filters_desc)

        if intent == Intent.CRIME_TRENDS:
            trend = qe.trends(self.store, filters)
            return formatter.format_trends(trend, filters_desc)

        if intent == Intent.CRIME_HOTSPOTS:
            hot = qe.hotspots(self.store, filters)
            return formatter.format_hotspots(hot, filters_desc)

        if intent == Intent.COMPARE_STATS:
            # Simple two-way compare against current filters vs. whole dataset;
            # a richer UI would let the officer specify both sides explicitly.
            comparison = qe.compare(self.store, [filters, {}])
            return formatter.format_compare(comparison)

        if intent == Intent.SUMMARIZE_FIR:
            case_id = context.case_id or self.memory.last_focused_case_id
            if not case_id and self.memory.last_results is not None and len(self.memory.last_results) == 1:
                case_id = self.memory.last_results.iloc[0]["Case_ID"]
            record = qe.get_case(self.store, case_id) if case_id else None
            if record is None:
                return "No matching records were found."
            return formatter.format_case_summary(record)

        if intent == Intent.FIND_SIMILAR:
            case_id = context.case_id or self.memory.last_focused_case_id
            similar = qe.find_similar(self.store, case_id) if case_id else None
            if similar is None:
                return "No matching records were found."
            return formatter.format_similar_cases(case_id, similar)

        if intent == Intent.OFFICER_LOOKUP:
            return ("Officer assignment data is not available in the connected "
                    "data source for this deployment.\n\n"
                    "Suggested Next Actions\n- Connect the officer-assignment API to enable this.")

        if intent == Intent.GENERATE_REPORT:
            stats = qe.analytics(self.store, filters)
            return formatter.format_analytics(stats, filters_desc) + (
                "\n(Report generation would export the above as PDF/DOCX "
                "via the report-generation service.)")

        return "No matching records were found."
