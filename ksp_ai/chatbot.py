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

from data.data_loader import CrimeDataStore
from memory.session import ConversationMemory
from nlu.pipeline import run_nlu
from nlu.intents import Intent
from clarification import clarifier
from query_engine import query_engine as qe
from response import formatter, suggestions


class KSPChatbot:
    def __init__(self, store: CrimeDataStore | None = None):
        self.store = store or CrimeDataStore()
        self.memory = ConversationMemory()

    def handle_turn(self, utterance: str, precomputed_nlu=None) -> str:
        self.memory.record("officer", utterance)

        # Callers that already need to run NLU for their own purposes (e.g. a
        # server computing a "Found N cases..." status message before this
        # turn completes) can pass that result in here instead of forcing NLU
        # + a full store.query() to run a second time for every turn.
        nlu_result = precomputed_nlu if precomputed_nlu is not None else run_nlu(utterance, self.store, self.memory)
        intent = nlu_result.intent
        entities = nlu_result.entities

        # LLM fallback already decided clarification is needed -- honor it directly.
        if nlu_result.llm_clarification_question:
            reply = nlu_result.llm_clarification_question
            self.memory.record("assistant", reply)
            return reply

        # Explicit "reset/clear filters" request. Handled before the
        # case-reference and refinement branches below since it must apply
        # regardless of what's currently in context, and must NOT be treated
        # as a refinement entity itself (previously there was no intent for
        # this at all, so phrases like "reset active search filters" fell
        # through to entity extraction, found nothing, and produced a
        # confusing "I did not recognize a crime type..." reply instead of
        # actually clearing anything).
        if intent == Intent.RESET_FILTERS:
            self.memory.clear_context()
            reply = "Active search filters have been reset. Start a new search whenever you're ready."
            self.memory.record("assistant", reply)
            return reply

        # Intents that act on a case already established in context/memory
        # (rather than introducing a fresh set of search filters). These are
        # answered for *this turn only*, using a case id resolved from (in
        # priority order) this utterance, the last focused case, or a
        # single-row last result -- never from context.intent, and never by
        # merging entities into the shared SearchContext.
        #
        # Two bugs used to live here:
        #  1. context.intent got permanently overwritten to e.g.
        #     "summarize_fir", so a later plain refinement like "only
        #     Jayanagar" (classified as REFINE_SEARCH, which itself never
        #     changes context.intent) would still resolve to SUMMARIZE_FIR
        #     and just re-summarize the same old case instead of running
        #     the intended search.
        #  2. Even after fixing (1), calling refine_search(entities) here
        #     merged this utterance's entities into the *shared* filter
        #     context -- e.g. "summarize case KSP/SB/2017/00025" leaks
        #     case_id="KSP/SB/2017/00025" (and, incidentally, year=2017
        #     parsed out of the case number itself) into context. The very
        #     next unrelated search ("only Jayanagar") then silently
        #     inherited that stale case_id/year filter and returned zero
        #     results instead of the real matches.
        # Using self.memory.last_focused_case_id (via focus_case()) instead
        # of context.case_id gives the same "summarize X" -> "find similar
        # cases" chaining without touching the shared search context at all.
        CASE_REFERENCE_INTENTS = (Intent.SUMMARIZE_FIR, Intent.FIND_SIMILAR, Intent.OFFICER_LOOKUP)

        if intent in CASE_REFERENCE_INTENTS:
            if entities.case_id:
                self.memory.focus_case(entities.case_id)
            effective_intent = intent
            context = self.memory.context

            clar = clarifier.check_clarification(effective_intent, context, self.memory)
            if clar.needs_clarification:
                self.memory.record("assistant", clar.question)
                return clar.question

            # Check the freshly-extracted entities too, not just context --
            # context is deliberately left untouched by this branch, so a
            # status word used in this very utterance (e.g. "summarize the
            # unsolved FIR") would otherwise never be flagged.
            unsupported_note = (clarifier.check_unsupported_field(context) or
                                 clarifier.check_unsupported_field(entities))
            reply = self._execute(effective_intent, context, unsupported_note)
            self.memory.record("assistant", reply)
            return reply

        # Decide whether this turn starts a new search or refines the active one.
        is_refinement = (
            intent == Intent.REFINE_SEARCH or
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

        # Station/crime-type-only utterances often classify as UNKNOWN even though
        # valid search filters were extracted — run a FIR search instead of falling
        # through to the generic "no matching records" response.
        if effective_intent == Intent.UNKNOWN and (
            context.police_station or context.crime_type or context.place_text or context.case_id
        ):
            effective_intent = Intent.SEARCH_FIR
            context.intent = Intent.SEARCH_FIR.value

        clar = clarifier.check_clarification(effective_intent, context, self.memory)
        if clar.needs_clarification:
            self.memory.record("assistant", clar.question)
            return clar.question

        unsupported_note = clarifier.check_unsupported_field(context)
        reply = self._execute(effective_intent, context, unsupported_note)

        self.memory.record("assistant", reply)
        return reply

    # ------------------------------------------------------------------
    def _execute(self, intent: Intent, context, unsupported_note) -> str:
        filters = context.as_filters()
        filters_desc = context.describe()

        if intent in (Intent.SEARCH_FIR, Intent.SEARCH_VEHICLE, Intent.SEARCH_SUSPECT,
                      Intent.SEARCH_EVIDENCE, Intent.MISSING_PERSON, Intent.WANTED_LOOKUP):
            result = qe.search(self.store, filters)
            self.memory.set_results(result.rows)
            if len(result.rows) == 1:
                self.memory.focus_case(result.rows.iloc[0]["Case_ID"])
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