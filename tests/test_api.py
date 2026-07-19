"""
test_api.py
-----------
Comprehensive tests for the KSP Crime Intelligence Assistant REST API.
Tests all endpoints exposed via FastAPI using httpx + pytest.

Run with:
    pytest tests/test_api.py -v
Or:
    python -m pytest tests/test_api.py -v
"""

import sys
import os

# Ensure project root and ksp_ai are on the path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, os.path.join(PROJECT_ROOT, "ksp_ai"))

import pytest
from fastapi.testclient import TestClient
from server import app


@pytest.fixture(scope="module")
def client():
    """Create a shared test client for the module."""
    return TestClient(app)


# ---------- Health & Vocab ----------

class TestHealthAndVocab:
    def test_health_check(self, client):
        resp = client.get("/api/v1/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"
        assert data["records_loaded"] > 0
        assert data["police_stations"] > 0
        assert data["crime_types"] > 0

    def test_vocab_returns_all_fields(self, client):
        resp = client.get("/api/v1/vocab")
        assert resp.status_code == 200
        data = resp.json()
        assert "police_stations" in data
        assert "crime_types" in data
        assert "years" in data
        assert len(data["police_stations"]) > 0
        assert len(data["crime_types"]) > 0
        assert len(data["years"]) > 0

    def test_vocab_contains_known_stations(self, client):
        resp = client.get("/api/v1/vocab")
        stations = resp.json()["police_stations"]
        # These stations are known to exist in the South Bengaluru dataset
        assert "Jayanagar" in stations
        assert "Basavanagudi" in stations


# ---------- Chat Endpoint ----------

class TestChat:
    def test_chat_basic_search(self, client):
        resp = client.post("/api/v1/chat", json={
            "message": "Show theft cases"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "session_id" in data
        assert "reply" in data
        assert "context" in data
        assert "suggestions" in data
        assert "Theft" in data["reply"] or "theft" in data["reply"].lower()

    def test_chat_creates_session(self, client):
        resp = client.post("/api/v1/chat", json={
            "message": "Show robbery cases"
        })
        data = resp.json()
        session_id = data["session_id"]
        assert session_id is not None
        assert len(session_id) > 0

    def test_chat_multi_turn_memory(self, client):
        # Turn 1: broad search
        r1 = client.post("/api/v1/chat", json={
            "message": "Show robbery cases"
        })
        session_id = r1.json()["session_id"]

        # Turn 2: refine with station
        r2 = client.post("/api/v1/chat", json={
            "message": "Only Basavanagudi",
            "session_id": session_id
        })
        data = r2.json()
        assert "Basavanagudi" in data["reply"]
        # Context should retain both crime type and station
        assert data["context"]["police_station"] == "Basavanagudi"

    def test_chat_empty_message_rejected(self, client):
        resp = client.post("/api/v1/chat", json={
            "message": ""
        })
        assert resp.status_code == 422  # Pydantic validation error

    def test_chat_analytics_intent(self, client):
        resp = client.post("/api/v1/chat", json={
            "message": "How many theft cases are there?"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "record(s)" in data["reply"] or "total" in data["reply"].lower()

    def test_chat_trends_intent(self, client):
        resp = client.post("/api/v1/chat", json={
            "message": "Show crime trends for robbery"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "Trend" in data["reply"] or "trend" in data["reply"].lower()

    def test_chat_hotspots_intent(self, client):
        resp = client.post("/api/v1/chat", json={
            "message": "Show crime hotspots"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "station" in data["reply"].lower() or "hotspot" in data["reply"].lower()

    def test_chat_case_summary(self, client):
        # First search to get a case ID
        r1 = client.post("/api/v1/chat", json={
            "message": "Show theft cases in 2018"
        })
        results = r1.json().get("last_results", [])
        if results:
            case_id = results[0].get("Case_ID")
            r2 = client.post("/api/v1/chat", json={
                "message": f"summarize {case_id}"
            })
            assert r2.status_code == 200
            assert case_id in r2.json()["reply"]

    def test_chat_gibberish_handled(self, client):
        resp = client.post("/api/v1/chat", json={
            "message": "zzqxx blorptastic nonsense"
        })
        assert resp.status_code == 200
        reply = resp.json()["reply"].lower()
        assert "did not" in reply or "understand" in reply or "rephrase" in reply

    def test_chat_clarification_on_ambiguous(self, client):
        resp = client.post("/api/v1/chat", json={
            "message": "summarize the FIR"
        })
        assert resp.status_code == 200
        reply = resp.json()["reply"].lower()
        assert "which" in reply or "case" in reply or "specify" in reply

    def test_chat_unsupported_field(self, client):
        # First set up a search context
        r1 = client.post("/api/v1/chat", json={"message": "Show theft cases"})
        session_id = r1.json()["session_id"]
        # Then ask for unsupported field
        r2 = client.post("/api/v1/chat", json={
            "message": "only solved ones",
            "session_id": session_id
        })
        assert "not available" in r2.json()["reply"].lower()


# ---------- Session Reset ----------

class TestSessionReset:
    def test_reset_existing_session(self, client):
        # Create a session
        r1 = client.post("/api/v1/chat", json={"message": "Show theft cases"})
        session_id = r1.json()["session_id"]

        # Reset it
        r2 = client.post("/api/v1/reset", json={"session_id": session_id})
        assert r2.status_code == 200
        assert r2.json()["status"] == "success"

    def test_reset_nonexistent_session(self, client):
        resp = client.post("/api/v1/reset", json={"session_id": "nonexistent-id"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "success"
        assert "New conversation" in resp.json()["message"]


# ---------- Case Timeline ----------

class TestCaseTimeline:
    def test_timeline_valid_case(self, client):
        # Get a valid case ID from the vocab/data
        r1 = client.post("/api/v1/chat", json={"message": "Show theft cases in 2018"})
        results = r1.json().get("last_results", [])
        if results:
            case_id = results[0]["Case_ID"]
            resp = client.get("/api/v1/cases/timeline", params={"case_id": case_id})
            assert resp.status_code == 200
            data = resp.json()
            assert data["case_id"] == case_id
            assert len(data["timeline"]) == 5
            assert data["timeline"][0]["status"] == "Incident Occurred"
            assert data["timeline"][1]["status"] == "FIR Registered"

    def test_timeline_nonexistent_case(self, client):
        resp = client.get("/api/v1/cases/timeline", params={"case_id": "FAKE/ID/123"})
        assert resp.status_code == 404


# ---------- Heatmap / Analytics ----------

class TestHeatmap:
    def test_heatmap_no_filters(self, client):
        resp = client.post("/api/v1/analytics/heatmap", json={})
        assert resp.status_code == 200
        data = resp.json()
        assert "total_points" in data
        assert "points" in data
        assert data["total_points"] >= 0

    def test_heatmap_with_crime_type_filter(self, client):
        resp = client.post("/api/v1/analytics/heatmap", json={
            "crime_type": "Ordinary Theft"
        })
        assert resp.status_code == 200
        data = resp.json()
        for point in data["points"][:5]:
            assert "lat" in point
            assert "lng" in point
            assert point["type"] == "Ordinary Theft"

    def test_heatmap_with_station_filter(self, client):
        resp = client.post("/api/v1/analytics/heatmap", json={
            "police_station": "Jayanagar"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_points"] >= 0

    def test_heatmap_with_date_range(self, client):
        resp = client.post("/api/v1/analytics/heatmap", json={
            "date_from": "2018-01-01",
            "date_to": "2018-12-31"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["total_points"] >= 0


# ---------- FastAPI /docs endpoint ----------

class TestDocs:
    def test_openapi_schema(self, client):
        resp = client.get("/openapi.json")
        assert resp.status_code == 200
        schema = resp.json()
        assert schema["info"]["title"] == "KSP Crime Intelligence Assistant API"
        assert "paths" in schema
        assert "/api/v1/chat" in schema["paths"]

    def test_swagger_ui_available(self, client):
        resp = client.get("/docs")
        assert resp.status_code == 200
        assert "swagger" in resp.text.lower()

    def test_redoc_available(self, client):
        resp = client.get("/redoc")
        assert resp.status_code == 200
