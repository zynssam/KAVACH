import sys
import os

# Setup path so we can import geo_intelligence and ksp_ai modules
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "geo_intelligence"))

import geo_cleaner
import geo_query
from data.data_loader import CrimeDataStore

def test_cleaner_loading():
    df = geo_cleaner.GeoCleaner.get_cleaned_data()
    assert df is not None
    assert len(df) == 9241
    # Check that coordinate types are normalized to float
    assert isinstance(df.iloc[0]["Latitude"], float)
    assert isinstance(df.iloc[0]["Longitude"], float)
    print("PASS: test_cleaner_loading")

def test_search_by_place():
    results = geo_query.search_by_place("Jayanagar")
    assert len(results) > 0
    # Every returned point should match our FIRMapPoint shape
    point = results[0]
    assert "case_id" in point
    assert "latitude" in point
    assert "longitude" in point
    assert "summary" in point
    assert "Jayanagar" in point["summary"] or "Jayanagar" in point["police_station"]
    print("PASS: test_search_by_place")

def test_search_by_radius():
    # Jayanagar centroid is approx 12.9264, 77.5557
    results = geo_query.search_by_radius(12.9264, 77.5557, 1.0)
    assert len(results) > 0
    # Every point should be within 1km
    for point in results:
        dist = geo_query.haversine_distance_pd(12.9264, 77.5557, point["latitude"], point["longitude"])
        assert dist <= 1.0
    print("PASS: test_search_by_radius")

def test_search_by_station():
    results = geo_query.search_by_station("Basavanagudi")
    assert len(results) > 0
    for point in results:
        assert point["police_station"] == "Basavanagudi"
    print("PASS: test_search_by_station")

def test_hotspot_clusters():
    clusters = geo_query.get_hotspot_clusters()
    assert len(clusters) > 0
    # Clusters should be sorted descending by count
    for i in range(len(clusters) - 1):
        assert clusters[i]["count"] >= clusters[i+1]["count"]
    # Check shape
    assert "center_lat" in clusters[0]
    assert "center_lng" in clusters[0]
    assert "top_crime_type" in clusters[0]
    print("PASS: test_hotspot_clusters")

if __name__ == "__main__":
    print("Running geo_intelligence backend tests...")
    test_cleaner_loading()
    test_search_by_place()
    test_search_by_radius()
    test_search_by_station()
    test_hotspot_clusters()
    print("All geo_intelligence backend tests passed.")
