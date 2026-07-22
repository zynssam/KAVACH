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

from geo_intelligence.geo_cleaner import GeoCleaner, STATION_CENTROIDS
from geo_intelligence.geo_query import _build_map_point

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
    """Enriches the chat response metadata with map availability and points."""
    if last_results is None or last_results.empty:
        return {"map_available": False, "map_points": []}

    is_location_query = detect_location_intent(utterance, context)

    if not is_location_query:
        return {"map_available": False, "map_points": []}

    # Look up the cleaned/geocoded coordinates for each Case_ID in last_results
    cleaned_df = GeoCleaner.get_cleaned_data()

    # Cast Case_ID to string on both sides — CSV reload can change dtype vs in-memory df
    cleaned_df = cleaned_df.copy()
    cleaned_df["Case_ID"] = cleaned_df["Case_ID"].astype(str)
    cleaned_lookup = cleaned_df.set_index("Case_ID").to_dict(orient="index")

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
