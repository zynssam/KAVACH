import os
import sys
import re
import pandas as pd

# Setup paths so we can import ksp_ai modules correctly
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, ".."))
ksp_ai_dir = os.path.join(project_root, "ksp_ai")
if project_root not in sys.path:
    sys.path.append(project_root)
if ksp_ai_dir not in sys.path:
    sys.path.append(ksp_ai_dir)

from geo_cleaner import GeoCleaner, STATION_CENTROIDS
from geo_query import _build_map_point

# Cache of {Case_ID (str) -> row dict} built from GeoCleaner's cleaned data.
# Rebuilt only when GeoCleaner's underlying cache has actually changed
# (tracked via its source mtime), instead of copying/reindexing the full
# dataframe on every single chat turn.
_lookup_cache: dict | None = None
_lookup_cache_mtime = object()  # sentinel that never equals a real mtime


def _get_case_id_lookup() -> dict:
    global _lookup_cache, _lookup_cache_mtime
    current_mtime = GeoCleaner._cached_source_mtime
    if _lookup_cache is not None and _lookup_cache_mtime == current_mtime:
        return _lookup_cache

    cleaned_df = GeoCleaner.get_cleaned_data()
    cleaned_df = cleaned_df.copy()
    cleaned_df["Case_ID"] = cleaned_df["Case_ID"].astype(str)
    _lookup_cache = cleaned_df.set_index("Case_ID").to_dict(orient="index")
    _lookup_cache_mtime = GeoCleaner._cached_source_mtime
    return _lookup_cache

LOCATION_KEYWORDS = [
    r"\bin\b", r"\bnear\b", r"\bat\b", r"\bwhere\b", r"\blocation\b",
    r"\bplace\b", r"\bstation\b", r"\bmap\b", r"\bheatmap\b",
    r"\bhotspots?\b", r"\bgps\b", r"\bcoordinates\b"
]

def detect_location_intent(utterance: str, context) -> bool:
    """Detects if the query has location intent based on text keywords or active filters."""
    # 1. Check active filters in the current search context
    if getattr(context, "police_station", None) or getattr(context, "place_text", None):
        return True

    # 2. Check the user utterance for location keywords
    text_l = utterance.lower()
    for kw in LOCATION_KEYWORDS:
        if re.search(kw, text_l):
            return True

    # 3. Check for specific station names in the utterance
    for station in STATION_CENTROIDS.keys():
        if station.lower() in text_l:
            return True

    return False

def enrich_with_map_data(last_results: pd.DataFrame, utterance: str, context) -> dict:
    """Enriches the chat response metadata with map availability and points.

    Every result set that has geocoded coordinates gets map data attached,
    every time -- we don't try to guess "location intent" from keywords in
    the utterance first. That keyword gate (detect_location_intent) meant a
    query like "robbery cases in Jayanagar last month" showed the map (it
    happens to contain "in"), but a query like "robbery cases last month"
    or "show me the worst 5 stations" did not, even though both produced
    the exact same kind of mappable results. The frontend already only
    renders the map button when map_available is True and points is
    non-empty, so there's no downside to always attaching it here.
    """
    if last_results is None or last_results.empty:
        return {"map_available": False, "map_points": []}

    # Look up the cleaned/geocoded coordinates for each Case_ID in last_results
    cleaned_lookup = _get_case_id_lookup()

    map_points = []
    for _, row in last_results.iterrows():
        case_id = str(row.get("Case_ID", ""))
        if case_id in cleaned_lookup:
            clean_row = cleaned_lookup[case_id]
            merged_row = row.copy()
            merged_row["Latitude"] = clean_row["Latitude"]
            merged_row["Longitude"] = clean_row["Longitude"]
            merged_row["geocode_source"] = clean_row["geocode_source"]

            map_points.append(_build_map_point(merged_row))

    map_available = len(map_points) > 0

    return {
        "map_available": map_available,
        "map_points": map_points
    }
