"""
formatter.py
------------
Renders query_engine outputs into the standard structured response format:
Summary / Key Findings / Important Details / Suggested Next Actions.

This module contains NO data-generation logic -- it only formats numbers
and rows that were already fetched from CrimeDataStore. This separation is
what guarantees the "never hallucinate" rule holds even as formatting
logic evolves independently of the data layer.
"""

from __future__ import annotations

import pandas as pd

MAX_LISTED_ROWS = 5


def _row_line(row: pd.Series) -> str:
    date_str = row["Date_parsed"].strftime("%d %b %Y") if pd.notna(row["Date_parsed"]) else "date unknown"
    return f"- {row['Case_ID']} | {row['Type']} | {row['Police Station']} | {date_str} | {row['Place']}"


def format_search_results(rows: pd.DataFrame, filters_description: str,
                           unsupported_note: str | None = None) -> str:
    if rows.empty:
        body = (
            "Summary\n"
            "No matching records were found.\n\n"
            "Key Findings\n"
            f"- Search criteria: {filters_description}\n"
            "- 0 records matched in the connected data source.\n\n"
            "Important Details\n"
            "- Confirm the district, crime type, or date range and try again.\n\n"
            "Suggested Next Actions\n"
            "- Broaden the search\n"
            "- Check spelling of the station name\n"
        )
        return body

    lines = [_row_line(r) for _, r in rows.head(MAX_LISTED_ROWS).iterrows()]
    more = len(rows) - MAX_LISTED_ROWS
    listing = "\n".join(lines)
    if more > 0:
        listing += f"\n- ...and {more} more record(s)"

    note_block = f"\n{unsupported_note}\n" if unsupported_note else ""

    return (
        "Summary\n"
        f"Found {len(rows)} matching record(s) for: {filters_description}.\n\n"
        "Key Findings\n"
        f"{listing}\n\n"
        "Important Details\n"
        f"- Search criteria applied: {filters_description}\n"
        f"{note_block}\n"
        "Suggested Next Actions\n"
        "- Find Similar Cases\n"
        "- Show Crime Hotspots\n"
        "- Generate Report\n"
        "- Summarize a specific FIR (provide its Case ID)\n"
    )


def format_analytics(stats: dict, filters_description: str) -> str:
    by_type = "\n".join(f"- {k}: {v}" for k, v in stats["by_type"].items()) or "- None"
    by_station = "\n".join(f"- {k}: {v}" for k, v in stats["by_station"].items()) or "- None"
    by_year = "\n".join(f"- {k}: {v}" for k, v in sorted(stats["by_year"].items())) or "- None"
    return (
        "Summary\n"
        f"{stats['total']} record(s) match: {filters_description}.\n\n"
        "Key Findings\n"
        f"By crime type:\n{by_type}\n\n"
        f"By police station:\n{by_station}\n\n"
        f"By year:\n{by_year}\n\n"
        "Important Details\n"
        f"- Total records analyzed: {stats['total']}\n\n"
        "Suggested Next Actions\n"
        "- Show Crime Trends\n"
        "- Show Crime Hotspots\n"
        "- Compare with another district or year\n"
    )


def format_trends(trend: dict, filters_description: str) -> str:
    points = "\n".join(f"- {year}: {count}" for year, count in sorted(trend["points"].items()))
    return (
        "Summary\n"
        f"Trend for {filters_description}: {trend['direction']} "
        f"({trend['total']} total record(s)).\n\n"
        "Key Findings\n"
        f"{points or '- No yearly data available'}\n\n"
        "Important Details\n"
        f"- Direction assessed strictly from year-over-year counts above.\n\n"
        "Suggested Next Actions\n"
        "- Compare Crime Statistics\n"
        "- Show Crime Hotspots\n"
        "- Generate Report\n"
    )


def format_hotspots(hotspot_list: list, filters_description: str) -> str:
    if not hotspot_list:
        return "Summary\nNo matching records were found.\n"
    lines = "\n".join(f"- {station}: {count} record(s)" for station, count in hotspot_list)
    return (
        "Summary\n"
        f"Top police station(s) by record count for: {filters_description}.\n\n"
        "Key Findings\n"
        f"{lines}\n\n"
        "Important Details\n"
        "- Ranking based strictly on record counts in the connected data source.\n\n"
        "Suggested Next Actions\n"
        "- Show Crime Timeline\n"
        "- Generate Report\n"
        "- Export PDF\n"
    )


def format_compare(comparison: list) -> str:
    lines = "\n".join(
        f"- Filters {c['filters']}: {c['count']} record(s)" for c in comparison
    )
    return (
        "Summary\n"
        "Comparison of the requested criteria.\n\n"
        "Key Findings\n"
        f"{lines}\n\n"
        "Important Details\n"
        "- Counts reflect the connected data source only.\n\n"
        "Suggested Next Actions\n"
        "- Show Crime Trends\n"
        "- Generate Report\n"
    )


def format_case_summary(record: pd.Series) -> str:
    date_str = record["Date_parsed"].strftime("%d %b %Y") if pd.notna(record["Date_parsed"]) else "Not available"
    time_str = record["Time_parsed"].strftime("%H:%M") if pd.notna(record["Time_parsed"]) else "Not available"
    return (
        "Summary\n"
        f"Case {record['Case_ID']}: {record['Type']} reported at {record['Police Station']} "
        f"Police Station.\n\n"
        "Key Findings\n"
        f"- Date: {date_str}\n"
        f"- Time: {time_str}\n"
        f"- Location: {record['Place']}\n\n"
        "Important Details\n"
        "- Victim: Not available in current data source\n"
        "- Suspect: Not available in current data source\n"
        "- Evidence: Not available in current data source\n"
        "- Current Status: Not available in current data source\n\n"
        "Suggested Next Actions\n"
        "- Find Similar Cases\n"
        "- Who is investigating this case? (requires officer-assignment data source)\n"
    )


def format_similar_cases(base_case_id: str, similar: pd.DataFrame) -> str:
    if similar.empty:
        return f"Summary\nNo similar cases were found for {base_case_id}.\n"
    lines = "\n".join(
        f"- {r['Case_ID']} | {r['Type']} | {r['Police Station']} | "
        f"{r['Date_parsed'].strftime('%d %b %Y') if pd.notna(r['Date_parsed']) else 'date unknown'}"
        for _, r in similar.iterrows()
    )
    return (
        "Summary\n"
        f"Found {len(similar)} case(s) similar to {base_case_id} "
        "(same crime type and police station).\n\n"
        "Key Findings\n"
        f"{lines}\n\n"
        "Suggested Next Actions\n"
        "- Generate Report\n"
        "- Show Crime Timeline\n"
    )


def permission_denied_message() -> str:
    return "You do not have permission to access this information."
