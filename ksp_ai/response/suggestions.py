"""
suggestions.py
--------------
Generates context-aware follow-up suggestions shown after a response
(handled separately from formatter.py's "Suggested Next Actions" text block
so a UI layer can also render these as clickable chips/buttons if desired).
"""

from nlu.intents import Intent

_DEFAULT = ["Find Similar Cases", "Show Crime Heatmap", "Generate Report", "Export PDF"]

_BY_INTENT = {
    Intent.SEARCH_FIR: ["Find Similar Cases", "Show Crime Hotspots", "Sort by Latest", "Summarize a Result"],
    Intent.CRIME_ANALYTICS: ["Show Crime Trends", "Compare Districts", "Generate Report"],
    Intent.CRIME_TRENDS: ["Compare Crime Statistics", "Show Crime Hotspots", "Generate Report"],
    Intent.CRIME_HOTSPOTS: ["Show Crime Timeline", "Generate Report", "Export PDF"],
    Intent.SUMMARIZE_FIR: ["Find Similar Cases", "Who Is Investigating This Case?"],
    Intent.FIND_SIMILAR: ["Generate Report", "Show Crime Timeline"],
}


def suggest_next_actions(intent: Intent) -> list:
    return _BY_INTENT.get(intent, _DEFAULT)
