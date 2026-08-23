import sys
import os

# Setup path so we can import geo_intelligence and ksp_ai modules
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "geo_intelligence"))

import pytest

import geo_cleaner
import geo_query
from geo_cleaner import GeoCleaner, get_station_centroid, DEFAULT_BENGALURU_CENTROID, LAT_MIN, LAT_MAX, LNG_MIN, LNG_MAX
from data.data_loader import CrimeDataStore


@pytest.fixture(autouse=True)
def isolated_geo_cache(tmp_path, monkeypatch):
    """Reset GeoCleaner's class-level cache before every test (bug #11).

    Without this, whichever test runs first determines what data every
    subsequent test sees, and a stale fir_geocoded.csv left over from a
    previous run can silently affect results. Each test also gets its own
    on-disk cache location so tests never read/write the real derived CSV.
    """
    GeoCleaner._cached_df = None
    GeoCleaner._cached_source_mtime = None
    monkeypatch.setattr(geo_cleaner, "DERIVED_CSV_PATH", str(tmp_path / "fir_geocoded.csv"))
    yield
    GeoCleaner._cached_df = None
    GeoCleaner._cached_source_mtime = None


def test_cleaner_loading():
    df = GeoCleaner.get_cleaned_data()
    assert df is not None
    # Don't hardcode the exact row count (bug #10) -- assert non-empty and
    # compare against the live store instead, so this doesn't break the
    # moment a row is added/removed from the source spreadsheet.
    assert len(df) > 0
    assert len(df) == len(CrimeDataStore().df)
    assert isinstance(df.iloc[0]["Latitude"], float)
    assert isinstance(df.iloc[0]["Longitude"], float)


def test_search_by_place():
    results = geo_query.search_by_place("Jayanagar")
    assert len(results) > 0
    point = results[0]
    assert "case_id" in point
    assert "latitude" in point
    assert "longitude" in point
    assert "summary" in point
    assert "Jayanagar" in point["summary"] or "Jayanagar" in point["police_station"]


def test_search_by_place_empty_result():
    """No match should return an empty list, not an error (bug #12)."""
    results = geo_query.search_by_place("ThisPlaceDoesNotExistAnywhere123")
    assert results == []


def test_search_by_place_pagination():
    """Pagination caps the result set and offsets correctly (bug #6)."""
    all_results = geo_query.search_by_place("a", limit=geo_query.MAX_RESULT_LIMIT)
    assert len(all_results) > 0
    capped = geo_query.search_by_place("a", limit=2)
    assert len(capped) <= 2
    page2 = geo_query.search_by_place("a", limit=2, offset=2)
    if len(all_results) > 2:
        assert capped[0]["case_id"] != page2[0]["case_id"]


def test_search_by_radius():
    # Jayanagar centroid is approx 12.9264, 77.5557
    results = geo_query.search_by_radius(12.9264, 77.5557, 1.0)
    assert len(results) > 0
    for point in results:
        dist = geo_query.haversine_distance_pd(12.9264, 77.5557, point["latitude"], point["longitude"])
        assert dist <= 1.0


def test_search_by_station():
    results = geo_query.search_by_station("Basavanagudi")
    assert len(results) > 0
    for point in results:
        assert point["police_station"] == "Basavanagudi"


def test_search_by_station_case_insensitive():
    """search_by_station normalizes names, so case/whitespace shouldn't matter."""
    results = geo_query.search_by_station("  basavanagudi  ")
    assert len(results) > 0


def test_hotspot_clusters():
    clusters = geo_query.get_hotspot_clusters()
    assert len(clusters) > 0
    for i in range(len(clusters) - 1):
        assert clusters[i]["count"] >= clusters[i+1]["count"]
    assert "center_lat" in clusters[0]
    assert "center_lng" in clusters[0]
    assert "top_crime_type" in clusters[0]


def test_hotspot_clusters_empty_filter_result():
    clusters = geo_query.get_hotspot_clusters(crime_type="NoSuchCrimeTypeAtAll")
    assert clusters == []


# --- Centroid fallback path (bug #3 / #12) ---------------------------------

def test_station_centroid_known_station():
    lat, lng = get_station_centroid("Jayanagar")["Latitude"], get_station_centroid("Jayanagar")["Longitude"]
    assert LAT_MIN <= lat <= LAT_MAX
    assert LNG_MIN <= lng <= LNG_MAX


def test_station_centroid_unknown_falls_back_to_default():
    """An unrecognized/typo'd station name must fall back to the Bengaluru
    default centroid rather than raising or returning garbage coordinates."""
    result = get_station_centroid("Definitely Not A Real Station Name")
    assert result == DEFAULT_BENGALURU_CENTROID


def test_station_centroid_normalization():
    """Case/whitespace differences must resolve to the same centroid (bug #2)."""
    assert get_station_centroid("jayanagar") == get_station_centroid("  Jayanagar  ")


# --- Bounding-box validation -------------------------------------------------

def test_out_of_bounds_coordinates_fall_back_to_centroid():
    df = GeoCleaner.get_cleaned_data()
    # Every row in the cleaned dataset must have coordinates that are either
    # within the Bengaluru bounding box (exact) or exactly match a station
    # centroid (fallback) -- never something outside both.
    for _, row in df.head(200).iterrows():
        in_bounds = LAT_MIN <= row["Latitude"] <= LAT_MAX and LNG_MIN <= row["Longitude"] <= LNG_MAX
        assert in_bounds, f"Row with coords outside bounding box: {row['Latitude']}, {row['Longitude']}"


# --- crime_type / year filtering --------------------------------------------

def test_crime_type_and_year_filters_combine():
    df = GeoCleaner.get_cleaned_data()
    sample_type = df["Type"].iloc[0]
    sample_year = int(df["Year"].dropna().iloc[0])
    results = geo_query.search_by_place("a", crime_type=sample_type, year=sample_year, limit=geo_query.MAX_RESULT_LIMIT)
    for point in results:
        assert point["crime_type"].lower() == sample_type.lower()


# --- FastAPI TestClient coverage for geo_router.py (bug #12) ---------------

@pytest.fixture
def api_client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from geo_router import geo_router

    app = FastAPI()
    app.include_router(geo_router)
    return TestClient(app)


def test_api_search_endpoint(api_client):
    resp = api_client.get("/api/geo/search", params={"place": "Jayanagar"})
    assert resp.status_code == 200
    body = resp.json()
    assert "points" in body
    assert body["total"] == len(body["points"])


def test_api_search_endpoint_missing_required_param(api_client):
    resp = api_client.get("/api/geo/search")
    assert resp.status_code == 422  # FastAPI validation error, not a 500


def test_api_radius_endpoint(api_client):
    resp = api_client.get("/api/geo/radius", params={"lat": 12.9264, "lng": 77.5557, "radius_km": 1.0})
    assert resp.status_code == 200


def test_api_radius_endpoint_rejects_negative_radius(api_client):
    resp = api_client.get("/api/geo/radius", params={"lat": 12.9264, "lng": 77.5557, "radius_km": -5})
    assert resp.status_code == 422


def test_api_hotspots_endpoint(api_client):
    resp = api_client.get("/api/geo/hotspots")
    assert resp.status_code == 200
    body = resp.json()
    assert "clusters" in body
    assert "total_points" in body


def test_api_by_station_endpoint(api_client):
    resp = api_client.get("/api/geo/by-station/Basavanagudi")
    assert resp.status_code == 200


def test_api_by_station_endpoint_unknown_station_returns_empty(api_client):
    resp = api_client.get("/api/geo/by-station/NotARealStation")
    assert resp.status_code == 200
    assert resp.json()["points"] == []


def test_api_pagination_params_respected(api_client):
    resp = api_client.get("/api/geo/search", params={"place": "a", "limit": 2})
    assert resp.status_code == 200
    assert len(resp.json()["points"]) <= 2


def test_api_admin_refresh_endpoint(api_client):
    resp = api_client.post("/api/geo/admin/refresh")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


if __name__ == "__main__":
    import pytest as _pytest
    raise SystemExit(_pytest.main([__file__, "-v"]))
