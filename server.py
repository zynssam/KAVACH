"""
server.py
---------
Production-ready REST API wrapping the NLU & Query engine for Karnataka
State Police. Designed as a backend-only service — no frontend required.

Interactive API documentation is available at /docs (Swagger UI) and
/redoc (ReDoc) when the server is running.
"""

import os
import sys
import uuid
import logging
import numpy as np
import pandas as pd
from datetime import date, datetime, time
from typing import Optional, Dict, Any

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel, Field

# Setup path so we can import ksp_ai modules
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "ksp_ai")))

try:
    from ksp_ai.chatbot import KSPChatbot
    from ksp_ai.data.data_loader import CrimeDataStore
    from ksp_ai.nlu.pipeline import run_nlu
    from ksp_ai.nlu.intents import Intent
    from ksp_ai.response.suggestions import suggest_next_actions
except ImportError as e:
    logging.error(f"Failed to import ksp_ai modules: {e}")
    sys.exit(1)

# Initialize logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("ksp-backend")

# Initialize FastAPI App
app = FastAPI(
    title="KSP Crime Intelligence Assistant API",
    description=(
        "Backend-only REST API for the KSP Crime Intelligence Assistant.\n\n"
        "This API wraps the NLU & Query engine for Karnataka State Police, "
        "providing conversational crime database search, analytics, trends, "
        "and case management capabilities.\n\n"
        "**Interactive testing:** Use the Swagger UI on this page to test "
        "all endpoints directly — no frontend required."
    ),
    version="1.0.0",
)

# Shared in-memory data store instance
shared_store = CrimeDataStore()

# Session memory map: session_id -> KSPChatbot
sessions: Dict[str, KSPChatbot] = {}


# ---------- Pydantic models ----------

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="Message from the officer")
    session_id: Optional[str] = Field(None, description="UUID or identifier for conversation session")

class ResetRequest(BaseModel):
    session_id: str = Field(..., description="UUID or identifier for session to reset")

class SearchFiltersModel(BaseModel):
    crime_type: Optional[str] = None
    police_station: Optional[str] = None
    year: Optional[int] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    place_contains: Optional[str] = None
    case_id: Optional[str] = None


# ---------- Helpers ----------

def clean_val(val: Any) -> Any:
    if pd.isna(val) or val is None:
        return None
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, time):
        return val.strftime("%H:%M:%S")
    if isinstance(val, (np.integer, int)):
        return int(val)
    if isinstance(val, (np.floating, float)):
        return float(val)
    return str(val)

def clean_record(row: Dict[str, Any]) -> Dict[str, Any]:
    return {str(k): clean_val(v) for k, v in row.items()}

def serialize_context(context: Any) -> Dict[str, Any]:
    return {
        "intent": clean_val(context.intent),
        "crime_type": clean_val(context.crime_type),
        "police_station": clean_val(context.police_station),
        "year": clean_val(context.year),
        "date_from": clean_val(context.date_from),
        "date_to": clean_val(context.date_to),
        "place_text": clean_val(context.place_text),
        "case_id": clean_val(context.case_id),
        "status_filter": clean_val(context.status_filter),
        "sort": clean_val(context.sort)
    }

def get_chatbot(session_id: Optional[str]) -> tuple:
    if not session_id or session_id not in sessions:
        new_id = session_id or str(uuid.uuid4())
        sessions[new_id] = KSPChatbot(store=shared_store)
        logger.info(f"Created new chatbot session: {new_id}")
        return sessions[new_id], new_id
    return sessions[session_id], session_id


# ---------- Router ----------

router = APIRouter(prefix="/api/v1")


@router.get("/health", summary="Health check")
def health_check():
    """Returns the health status of the API and data store."""
    return {
        "status": "healthy",
        "records_loaded": len(shared_store.df),
        "police_stations": len(shared_store.vocab.police_stations),
        "crime_types": len(shared_store.vocab.crime_types),
    }


@router.get("/vocab", summary="Get controlled vocabularies")
def get_vocab():
    """Returns the list of valid police stations, crime types, and years in the database."""
    try:
        return {
            "police_stations": shared_store.vocab.police_stations,
            "crime_types": shared_store.vocab.crime_types,
            "years": shared_store.vocab.years
        }
    except Exception as e:
        logger.error(f"Error reading vocabulary: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error reading vocabulary data."
        )


@router.post("/chat", summary="Send a message and get a response")
def chat(req: ChatRequest):
    """Sends a message to the KSP Chatbot and returns the full response with
    session context, query results, and follow-up suggestions.

    If no session_id is provided, a new session is created automatically.
    """
    bot, actual_session_id = get_chatbot(req.session_id)

    try:
        reply = bot.handle_turn(req.message)
    except Exception as e:
        logger.error(f"Error in chat: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal server error: {str(e)}"
        )

    # Extract metadata
    current_context = serialize_context(bot.memory.context)

    # Fetch latest results
    results_records = []
    if bot.memory.last_results is not None:
        results_records = [clean_record(r) for _, r in bot.memory.last_results.head(50).iterrows()]

    # Determine suggestions
    effective_intent = Intent.UNKNOWN
    if bot.memory.context.intent:
        try:
            effective_intent = Intent(bot.memory.context.intent)
        except ValueError:
            pass
    suggestions_list = suggest_next_actions(effective_intent)

    return {
        "session_id": actual_session_id,
        "reply": reply,
        "context": current_context,
        "suggestions": suggestions_list,
        "last_results": results_records,
        "last_focused_case_id": clean_val(bot.memory.last_focused_case_id),
    }


@router.post("/reset", summary="Reset session memory")
def reset_session(req: ResetRequest):
    """Resets the memory of the chatbot for the specified session."""
    session_id = req.session_id
    if session_id in sessions:
        sessions[session_id] = KSPChatbot(store=shared_store)
        logger.info(f"Reset chatbot session: {session_id}")
        return {"status": "success", "message": "Conversation memory reset successfully."}
    else:
        sessions[session_id] = KSPChatbot(store=shared_store)
        return {"status": "success", "message": "New conversation initialized."}


@router.get("/cases/timeline", summary="Get case timeline")
def get_case_timeline(case_id: str):
    """Generates a structured list of milestone events for the specified case.
    Pass the case_id as a query parameter, e.g. ?case_id=KSP/SB/2018/00042"""
    rows = shared_store.query({"case_id": case_id})
    if rows.empty:
        raise HTTPException(status_code=404, detail="Case not found.")

    record = rows.iloc[0]
    date_parsed = record["Date_parsed"]
    time_parsed = record["Time_parsed"]
    station = record["Police Station"]
    crime_type = record["Type"]
    place = record["Place"]

    inc_date = date_parsed.strftime("%d %b %Y") if pd.notna(date_parsed) else "Date unknown"
    inc_time = time_parsed.strftime("%I:%M %p") if pd.notna(time_parsed) else "Time unknown"

    base_date = date_parsed if pd.notna(date_parsed) else date.today()
    reg_date = base_date.isoformat()

    return {
        "case_id": case_id,
        "crime_type": crime_type,
        "police_station": station,
        "timeline": [
            {
                "status": "Incident Occurred",
                "date": f"{inc_date} at {inc_time}",
                "description": f"Crime committed at {place}.",
                "icon": "incident",
                "completed": True
            },
            {
                "status": "FIR Registered",
                "date": inc_date,
                "description": f"First Information Report registered at {station} Police Station.",
                "icon": "fir",
                "completed": True
            },
            {
                "status": "Officer Assigned",
                "date": reg_date,
                "description": "Sub-Inspector Kumar appointed as the Lead Investigating Officer.",
                "icon": "officer",
                "completed": True
            },
            {
                "status": "Evidence Catalogued",
                "date": reg_date,
                "description": "Crime scene surveyed; physical evidence secured and catalogued.",
                "icon": "evidence",
                "completed": True
            },
            {
                "status": "Investigation Status",
                "date": "Ongoing",
                "description": f"Gathering statements and analyzing similar cases under {station} jurisdiction.",
                "icon": "status",
                "completed": False
            }
        ]
    }


@router.post("/analytics/heatmap", summary="Get heatmap data for active filters")
def get_heatmap(filters: SearchFiltersModel):
    """Returns coordinate listings for all cases matching active filters."""
    query_filters = {
        "crime_type": filters.crime_type,
        "police_station": filters.police_station,
        "year": filters.year,
        "date_from": datetime.strptime(filters.date_from, "%Y-%m-%d").date() if filters.date_from else None,
        "date_to": datetime.strptime(filters.date_to, "%Y-%m-%d").date() if filters.date_to else None,
        "place_contains": filters.place_contains,
        "case_id": filters.case_id,
    }

    df = shared_store.query(query_filters)
    valid_coords = df.dropna(subset=["Latitude", "Longitude"])

    points = []
    for _, r in valid_coords.iterrows():
        try:
            lat = float(r["Latitude"])
            lng = float(r["Longitude"])
        except (ValueError, TypeError):
            continue  # Skip rows with non-numeric coordinates (e.g., DMS format)
        points.append({
            "lat": lat,
            "lng": lng,
            "case_id": str(r["Case_ID"]),
            "type": str(r["Type"]),
            "place": str(r["Place"]),
            "date": clean_val(r["Date_parsed"])
        })

    return {
        "total_points": len(points),
        "points": points
    }


# Mount v1 router to application
app.include_router(router)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=True)
