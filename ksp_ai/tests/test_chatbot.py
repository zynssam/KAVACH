"""
test_chatbot.py
----------------
Lightweight smoke tests (pure `assert`, no pytest dependency required) that
exercise the core behaviors called out in the spec: multi-turn memory,
entity extraction incl. typo correction, clarification, hallucination
prevention (empty results), and unsupported-field handling.

Run with: python3 tests/test_chatbot.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from chatbot import KSPChatbot
from data.data_loader import CrimeDataStore


def test_multi_turn_narrowing():
    bot = KSPChatbot()
    r1 = bot.handle_turn("Show robbery cases")
    assert "Robbery" in r1
    assert "Found" in r1

    r2 = bot.handle_turn("Only Basavanagudi")
    assert "Basavanagudi" in r2
    assert bot.memory.context.crime_type == "Robbery"
    assert bot.memory.context.police_station == "Basavanagudi"
    print("PASS: test_multi_turn_narrowing")


def test_typo_correction():
    bot = KSPChatbot()
    bot.handle_turn("Show theft cases")
    bot.handle_turn("Only Jaynagar")  # misspelling of Jayanagar
    assert bot.memory.context.police_station == "Jayanagar"
    print("PASS: test_typo_correction")


def test_no_hallucination_on_empty_results():
    bot = KSPChatbot()
    reply = bot.handle_turn("Show rape cases in Konanakunte")
    # Whatever the true count is, an empty result must say so explicitly,
    # never invent a record.
    store = CrimeDataStore()
    actual = store.query({"crime_type": "Rape", "police_station": "Konanakunte"})
    if actual.empty:
        assert "No matching records were found" in reply
    print("PASS: test_no_hallucination_on_empty_results")


def test_clarification_when_missing_slots():
    bot = KSPChatbot()
    reply = bot.handle_turn("summarize the FIR")
    assert "which" in reply.lower() or "case" in reply.lower()
    print("PASS: test_clarification_when_missing_slots")


def test_unsupported_field_flagged_not_silently_dropped():
    bot = KSPChatbot()
    bot.handle_turn("Show theft cases")
    reply = bot.handle_turn("only solved ones")
    assert "not available" in reply.lower()
    print("PASS: test_unsupported_field_flagged_not_silently_dropped")


def test_case_summary_and_similar_flow():
    store = CrimeDataStore()
    # PostgreSQL-backed store: pull a 2018 sample via the query() method
    # rather than the legacy in-memory ``store.df`` attribute.
    sample_id = store.query({"year": 2018}).iloc[0]["Case_ID"]
    bot = KSPChatbot(store=store)
    r1 = bot.handle_turn(f"summarize {sample_id}")
    assert sample_id in r1
    r2 = bot.handle_turn("find similar cases")
    assert "Suggested Next Actions" in r2 or "No similar cases" in r2
    print("PASS: test_case_summary_and_similar_flow")


def test_gibberish_does_not_silently_repeat():
    bot = KSPChatbot()
    bot.handle_turn("Show theft cases")
    reply = bot.handle_turn("zzqxx blorptastic")
    assert "did not recognize" in reply.lower()
    print("PASS: test_gibberish_does_not_silently_repeat")


if __name__ == "__main__":
    test_multi_turn_narrowing()
    test_typo_correction()
    test_no_hallucination_on_empty_results()
    test_clarification_when_missing_slots()
    test_unsupported_field_flagged_not_silently_dropped()
    test_case_summary_and_similar_flow()
    test_gibberish_does_not_silently_repeat()
    print("\nAll tests passed.")
