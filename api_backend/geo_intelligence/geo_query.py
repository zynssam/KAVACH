import os
import sys
import numpy as np
import pandas as pd
import math

# Setup paths so we can import ksp_ai modules correctly
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, ".."))
ksp_ai_dir = os.path.join(project_root, "ksp_ai")
if current_dir not in sys.path:
    sys.path.append(current_dir)
if project_root not in sys.path:
    sys.path.append(project_root)
if ksp_ai_dir not in sys.path:
    sys.path.append(ksp_ai_dir)

from geo_cleaner import GeoCleaner, STATION_CENTROIDS
from data.data_loader import normalize_station

def haversine_distance_pd(lat, lon, lat_series, lon_series):
    """Calculates haversine distance vectorially in km."""
    R = 6371.0
    
    dlat = np.radians(lat_series - lat)
    dlon = np.radians(lon_series - lon)
    
    a = np.sin(dlat / 2)**2 + np.cos(np.radians(lat)) * np.cos(np.radians(lat_series)) * np.sin(dlon / 2)**2
    c = 2 * np.arcsin(np.sqrt(a))
    
    return R * c

def _format_date(val) -> str:
    if pd.isna(val) or val is None:
        return "Unknown Date"
    if isinstance(val, (pd.Timestamp, np.datetime64)):
        return val.strftime("%Y-%m-%d")
    return str(val)

def _build_map_point(row) -> dict:
    date_str = _format_date(row.get("Date_parsed"))
    place = str(row.get("Place", "")).strip().replace("\n", " ")
    crime_type = str(row.get("Type", ""))
    station = str(row.get("Police Station", ""))
    case_id = str(row.get("Case_ID", ""))
    status = "Pending"  # default placeholder status
    
    summary = f"{crime_type} at {place} on {date_str} ({station} PS)"
    
    return {
        "case_id": case_id,
        "crime_type": crime_type,
        "police_station": station,
        "date": date_str,
        "status": status,
        "latitude": float(row["Latitude"]),
        "longitude": float(row["Longitude"]),
        "summary": summary,
        "geocode_source": str(row.get("geocode_source", "exact"))
    }

DEFAULT_RESULT_LIMIT = 500
MAX_RESULT_LIMIT = 2000


def _paginate(df: pd.DataFrame, limit: int = DEFAULT_RESULT_LIMIT, offset: int = 0) -> pd.DataFrame:
    """Cap/paginate a result set instead of returning every matching point --
    an unbounded query (broad radius, common place-name substring, etc.) could
    otherwise dump the whole dataset in one response."""
    limit = max(1, min(limit or DEFAULT_RESULT_LIMIT, MAX_RESULT_LIMIT))
    offset = max(0, offset or 0)
    return df.iloc[offset:offset + limit]


def _apply_optional_filters(df: pd.DataFrame, crime_type: str = None, year: int = None) -> pd.DataFrame:
    res = df
    if crime_type:
        res = res[res["Type"].str.lower() == crime_type.lower()]
    if year:
        res = res[res["Year"] == year]
    return res

def search_by_place(place: str, crime_type: str = None, year: int = None,
                     limit: int = DEFAULT_RESULT_LIMIT, offset: int = 0) -> list[dict]:
    """Search by place name (substring match) or police station name."""
    df = GeoCleaner.get_cleaned_data()
    
    # Substring search in Place or Police Station
    needle = place.lower().strip()
    mask = (
        df["Place"].astype(str).str.lower().str.contains(needle, na=False) |
        df["Police Station"].astype(str).str.lower().str.contains(needle, na=False)
    )
    
    matched = df[mask]
    matched = _apply_optional_filters(matched, crime_type, year)
    matched = _paginate(matched, limit, offset)
    
    return [_build_map_point(row) for _, row in matched.iterrows()]

def search_by_radius(lat: float, lng: float, radius_km: float, crime_type: str = None, year: int = None,
                     limit: int = DEFAULT_RESULT_LIMIT, offset: int = 0) -> list[dict]:
    """Search for incidents within a specified radius (km) around a point."""
    df = GeoCleaner.get_cleaned_data()
    
    if df.empty:
        return []
        
    distances = haversine_distance_pd(lat, lng, df["Latitude"], df["Longitude"])
    matched = df[distances <= radius_km].copy()
    matched["distance"] = distances[distances <= radius_km]
    
    matched = _apply_optional_filters(matched, crime_type, year)
    matched = matched.sort_values(by="distance")
    matched = _paginate(matched, limit, offset)
    
    return [_build_map_point(row) for _, row in matched.iterrows()]

def search_by_station(station_name: str, crime_type: str = None, year: int = None,
                       limit: int = DEFAULT_RESULT_LIMIT, offset: int = 0) -> list[dict]:
    """Search for incidents associated with a specific police station name."""
    df = GeoCleaner.get_cleaned_data()

    needle = normalize_station(station_name)
    matched = df[df["Police Station"].map(normalize_station) == needle]

    matched = _apply_optional_filters(matched, crime_type, year)
    matched = _paginate(matched, limit, offset)

    return [_build_map_point(row) for _, row in matched.iterrows()]

def get_hotspot_clusters(crime_type: str = None, year: int = None, grid_size: float = 0.005) -> list[dict]:
    """Group incidents by a spatial grid and return clustered hotspot details."""
    df = GeoCleaner.get_cleaned_data()
    df = _apply_optional_filters(df, crime_type, year)
    
    if df.empty:
        return []
        
    # Bucket via integer grid indices (not float * grid_size) to avoid
    # floating-point rounding producing near-duplicate keys near cell
    # boundaries, which previously could split one cluster into two.
    df["grid_lat_idx"] = (df["Latitude"] / grid_size).round().astype(int)
    df["grid_lng_idx"] = (df["Longitude"] / grid_size).round().astype(int)
    
    grouped = df.groupby(["grid_lat_idx", "grid_lng_idx"])
    clusters = []
    
    for (glat_idx, glng_idx), group in grouped:
        count = len(group)
        # Find the most common crime type in this grid cell
        top_crime = group["Type"].mode().iloc[0] if not group["Type"].empty else "Unknown"
        
        clusters.append({
            "center_lat": float(glat_idx) * grid_size,
            "center_lng": float(glng_idx) * grid_size,
            "count": int(count),
            "top_crime_type": str(top_crime)
        })
        
    # Sort clusters by size descending
    clusters.sort(key=lambda c: c["count"], reverse=True)
    return clusters
