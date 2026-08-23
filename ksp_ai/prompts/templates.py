"""
templates.py
------------
Reusable prompt templates for the LLM-backed generation tasks described in
the spec (FIR summarization, trend explanation, comparison narration,
officer lookup phrasing, similar-case recommendation, clarification
generation, report generation).

Every template is deliberately built as: "Here is the exact data the
backend returned. Describe/summarize ONLY this." This is what prevents
hallucination even when an LLM call is used for fluent phrasing -- the
model is never asked to recall or guess case facts, only to phrase facts
it is handed.

These templates are plain Python format strings (no external templating
dependency) so they can be used identically whether the caller is this
prototype's LLM fallback, or a production service wired to the real
Anthropic API.
"""

from prompts.system_prompt import KSP_SYSTEM_PROMPT


def fir_summary_prompt(case_record: dict) -> dict:
    return {
        "system": KSP_SYSTEM_PROMPT,
        "user": f"""Summarize the following case record for an officer.
Use ONLY the fields given below. If a field is not present, write
"Not available in current data source" for that field -- do not infer it.

Case record (JSON):
{case_record}

Produce the summary using this structure:
Incident Summary
Victim
Suspect
Evidence
Timeline
Current Status
Pending Investigation
""",
    }


def crime_trend_prompt(trend_data: dict, filters_description: str) -> dict:
    return {
        "system": KSP_SYSTEM_PROMPT,
        "user": f"""Explain the following crime trend data in plain,
professional language for a police officer. Use ONLY the numbers given.
Do not invent causes; only describe the observed pattern (increasing,
decreasing, stable) and the underlying figures.

Filters applied: {filters_description}
Trend data (year -> count): {trend_data.get('points')}
Overall direction: {trend_data.get('direction')}
Total records: {trend_data.get('total')}
""",
    }


def crime_comparison_prompt(comparison_results: list) -> dict:
    return {
        "system": KSP_SYSTEM_PROMPT,
        "user": f"""Compare the following crime statistics sets. Use ONLY
the counts given below; do not add outside context.

Comparison data: {comparison_results}

Present a short comparison highlighting which set has a higher count and
by how much.
""",
    }


def officer_lookup_prompt(officer_data: dict) -> dict:
    return {
        "system": KSP_SYSTEM_PROMPT,
        "user": f"""Present the following officer record to the requesting
officer. Use ONLY the fields given. If officer data is not available in the
connected data source, say so explicitly instead of guessing.

Officer data: {officer_data}
""",
    }


def similar_case_prompt(base_case: dict, similar_cases: list) -> dict:
    return {
        "system": KSP_SYSTEM_PROMPT,
        "user": f"""A search for cases similar to the case below returned the
following candidate records from the database. Use ONLY these records.

Base case: {base_case}
Similar cases found: {similar_cases}

List each similar case with its case ID, station, and date, and briefly
note what makes it similar (same crime type and/or station).
""",
    }


def clarification_prompt(utterance: str, conversation_context: str, ambiguity_reason: str) -> dict:
    return {
        "system": KSP_SYSTEM_PROMPT,
        "user": f"""The officer's utterance below is ambiguous or
incomplete. Generate ONE precise clarifying question. Do not answer the
underlying query.

Conversation so far: {conversation_context}
Latest utterance: {utterance}
Reason clarification is needed: {ambiguity_reason}
""",
    }


def report_generation_prompt(report_data: dict, report_type: str) -> dict:
    return {
        "system": KSP_SYSTEM_PROMPT,
        "user": f"""Generate a {report_type} report using ONLY the data
below. Do not add any record, statistic, or statement not present in this
data.

Report data: {report_data}

Structure the report as:
Summary
Key Findings
Important Details
Suggested Next Actions
""",
    }
