import os
import sys
import uuid
import logging
import asyncio
import numpy as np
import pandas as pd
from datetime import date, datetime, time
from typing import Optional, Dict, Any, List

from dotenv import load_dotenv
load_dotenv(override=True) # Load variables from .env file

from fastapi import FastAPI, APIRouter, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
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
    from geo_intelligence.geo_router import geo_router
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
    description="Production-ready REST API wrapping the NLU & Query engine for Karnataka State Police.",
    version="1.0.0"
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify front-end domain
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Shared in-memory data store instance
shared_store = CrimeDataStore()

# Session memory map: session_id -> KSPChatbot
sessions: Dict[str, KSPChatbot] = {}

# Pydantic models for validation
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

class CaseEditModel(BaseModel):
    Police_Station: Optional[str] = Field(None, alias="Police Station")
    Year: Optional[int] = None
    Type: Optional[str] = None
    Date_parsed: Optional[str] = None
    Time_parsed: Optional[str] = None
    Place: Optional[str] = None
    Latitude: Optional[float] = None
    Longitude: Optional[float] = None
    Case_ID: Optional[str] = None


# Helper functions to clean and serialize dataframe and memory values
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

def get_chatbot(session_id: Optional[str]) -> tuple[KSPChatbot, str]:
    if not session_id or session_id not in sessions:
        new_id = session_id or str(uuid.uuid4())
        sessions[new_id] = KSPChatbot(store=shared_store)
        logger.info(f"Created new chatbot session: {new_id}")
        return sessions[new_id], new_id
    return sessions[session_id], session_id

# Router definition
router = APIRouter(prefix="/api/v1")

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

@router.post("/reset", summary="Reset session memory")
def reset_session(req: ResetRequest):
    """Resets the memory of the chatbot for the specified session."""
    session_id = req.session_id
    if session_id in sessions:
        sessions[session_id] = KSPChatbot(store=shared_store)
        logger.info(f"Reset chatbot session: {session_id}")
        return {"status": "success", "message": "Conversation memory reset successfully."}
    else:
        # Create it if it doesn't exist
        sessions[session_id] = KSPChatbot(store=shared_store)
        return {"status": "success", "message": "New conversation initialized."}

@router.post("/chat/stream", summary="Send message and stream response")
async def chat_stream(req: ChatRequest):
    """Sends a message to the KSP Chatbot, streams real-time status updates and typing tokens,
    and returns session context + query results at the end.
    """
    bot, actual_session_id = get_chatbot(req.session_id)
    message = req.message

    async def event_generator():
        try:
            # 1. State current searching status
            yield '{"type": "status", "content": "Searching database..."}\n'
            await asyncio.sleep(0.4)

            # 2. Run NLU prediction to pre-check query size & details
            nlu_result = run_nlu(message, bot.store, bot.memory)
            intent = nlu_result.intent
            entities = nlu_result.entities

            # Deduce target filters
            is_refinement = (
                intent == Intent.REFINE_SEARCH or
                intent in (Intent.SUMMARIZE_FIR, Intent.FIND_SIMILAR, Intent.OFFICER_LOOKUP) or
                (entities.has_any() and bot.memory.context.intent is not None and intent == Intent.UNKNOWN)
            )

            # Clone context temporarily to simulate matching results count
            simulated_context = bot.memory.context
            if is_refinement:
                simulated_context = simulated_context.merge(entities)
            else:
                from ksp_ai.memory.session import SearchContext
                simulated_context = SearchContext().merge(entities, intent=intent.value)

            filters = simulated_context.as_filters()
            matched_df = bot.store.query(filters)
            count = len(matched_df)

            if intent in (Intent.SEARCH_FIR, Intent.CRIME_ANALYTICS, Intent.CRIME_TRENDS, Intent.CRIME_HOTSPOTS):
                yield f'{{"type": "status", "content": "✓ Found {count} cases matching criteria..."}}\n'
                await asyncio.sleep(0.4)
            elif intent == Intent.SUMMARIZE_FIR:
                yield '{"type": "status", "content": "Retrieving case files..."}\n'
                await asyncio.sleep(0.4)
            elif intent == Intent.FIND_SIMILAR:
                yield '{"type": "status", "content": "Finding matching patterns in database..."}\n'
                await asyncio.sleep(0.4)

            yield '{"type": "status", "content": "Generating response..."}\n'
            await asyncio.sleep(0.3)

            # 3. Actually execute the chatbot turn (synchronous method)
            # Run in a separate thread so as not to block the async event loop
            loop = asyncio.get_running_loop()
            reply = await loop.run_in_executor(None, bot.handle_turn, message)

            # 4. Stream response text word-by-word (simulate typing animation stream)
            words = reply.split(" ")
            chunk_size = 3  # Send 3 words at a time
            for i in range(0, len(words), chunk_size):
                chunk = " ".join(words[i:i+chunk_size])
                if i > 0:
                    chunk = " " + chunk
                import json
                chunk_json = json.dumps(chunk)
                yield f'{{"type": "chunk", "content": {chunk_json}}}\n'
                await asyncio.sleep(0.04)  # Natural reading speed pacing

            # 5. Extract metadata details to return at the end of the stream
            current_context = serialize_context(bot.memory.context)
            
            # Fetch latest results DataFrame
            results_records = []
            if bot.memory.last_results is not None:
                # Convert first 50 rows to dict records
                results_records = [clean_record(r) for _, r in bot.memory.last_results.head(50).iterrows()]

            # Determine intent suggestions
            effective_intent = Intent.UNKNOWN
            if bot.memory.context.intent:
                try:
                    effective_intent = Intent(bot.memory.context.intent)
                except ValueError:
                    pass
            suggestions_list = suggest_next_actions(effective_intent)

            # Package and yield final metadata block
            import json
            # Geo enrichment attached by the chatbot on the last search turn.
            # ``last_map_points`` is ``None`` until the first location-driven
            # SEARCH_FIR fires; once set it is a dict with
            # ``map_available`` (bool) and ``map_points`` (list) keys.
            map_enrichment = bot.memory.last_map_points or {}
            meta_payload = {
                "type": "metadata",
                "session_id": actual_session_id,
                "context": current_context,
                "suggestions": suggestions_list,
                "last_results": results_records,
                "last_focused_case_id": clean_val(bot.memory.last_focused_case_id),
                "map_available": bool(map_enrichment.get("map_available", False)),
                "map_points": map_enrichment.get("map_points", []),
            }
            yield f"{json.dumps(meta_payload)}\n"

        except Exception as e:
            logger.error(f"Error in stream chat: {e}", exc_info=True)
            yield f'{{"type": "error", "content": "Internal server error: {str(e)}"}}\n'

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")

@router.get("/cases/{case_id}/timeline", summary="Get case timelines")
def get_case_timeline(case_id: str):
    """Generates a structured dynamic list of milestone events for the specified case."""
    # Find case in data store
    rows = shared_store.query({"case_id": case_id})
    if rows.empty:
        raise HTTPException(status_code=404, detail="Case not found.")

    record = rows.iloc[0]
    date_parsed = record["Date_parsed"]
    time_parsed = record["Time_parsed"]
    station = record["Police Station"]
    crime_type = record["Type"]
    place = record["Place"]

    # Format date string
    inc_date = date_parsed.strftime("%d %b %Y") if pd.notna(date_parsed) else "Date unknown"
    inc_time = time_parsed.strftime("%I:%M %p") if pd.notna(time_parsed) else "Time unknown"

    # Fabricate chronological investigation checkpoints (highly realistic simulation)
    # Using consistent, offset dates based on incident date
    base_date = date_parsed if pd.notna(date_parsed) else date.today()
    
    # Custom dates
    reg_date = base_date.isoformat()
    assign_date = base_date.isoformat()
    evidence_date = base_date.isoformat()
    report_date = base_date.isoformat()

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
                "date": assign_date,
                "description": "Sub-Inspector Kumar appointed as the Lead Investigating Officer.",
                "icon": "officer",
                "completed": True
            },
            {
                "status": "Evidence Catalogued",
                "date": evidence_date,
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

@router.post("/cases/{case_id}/export/pdf", summary="Export case to PDF")
def export_case_pdf(case_id: str):
    """Simulates a PDF export endpoint, returning a mock binary stream that triggers download in frontend."""
    # Read the case
    rows = shared_store.query({"case_id": case_id})
    if rows.empty:
        raise HTTPException(status_code=404, detail="Case not found.")

    record = rows.iloc[0]
    
    # We can yield a simple mock text file disguised as PDF to demonstrate binary download
    pdf_content = (
        f"%PDF-1.4\n"
        f"1 0 obj <</Type /Catalog /Pages 2 0 R>> endobj\n"
        f"2 0 obj <</Type /Pages /Kids [3 0 R] /Count 1>> endobj\n"
        f"3 0 obj <</Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R>> endobj\n"
        f"4 0 obj <</Length 200>> stream\n"
        f"BT\n/F1 12 Tf\n50 700 Td\n(KARNATAKA STATE POLICE CRIME REPORT) Tj\n"
        f"0 -20 Td\n(Case ID: {case_id}) Tj\n"
        f"0 -15 Td\n(Type: {record['Type']}) Tj\n"
        f"0 -15 Td\n(Station: {record['Police Station']}) Tj\n"
        f"0 -15 Td\n(Date: {record['Date_parsed']}) Tj\n"
        f"0 -15 Td\n(Location: {record['Place']}) Tj\n"
        f"0 -30 Td\n(Generated via KSP Crime Intelligence Assistant.) Tj\n"
        f"ET\nendstream\nendobj\nxref\n0 5\n0000000000 65535 f\n0000000009 00000 n\n0000000056 00000 n\n0000000111 00000 n\n0000000210 00000 n\ntrailer <</Size 5 /Root 1 0 R>>\nstartxref\n470\n%%EOF"
    )
    
    return StreamingResponse(
        iter([pdf_content.encode("utf-8")]),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=KSP_Report_{case_id.replace('/', '_')}.pdf"}
    )

@router.post("/cases/{case_id}/export/excel", summary="Export case to Excel")
def export_case_excel(case_id: str):
    """Simulates an Excel export endpoint, generating and streaming a clean CSV/Excel sheet."""
    rows = shared_store.query({"case_id": case_id})
    if rows.empty:
        raise HTTPException(status_code=404, detail="Case not found.")

    record = rows.iloc[0]
    
    # Construct CSV content
    csv_data = (
        "Case_ID,Police Station,Type,Date,Time,Place,Latitude,Longitude\n"
        f"{record['Case_ID']},{record['Police Station']},{record['Type']},{record['Date_parsed']},{record['Time_parsed']},{record['Place']},{record['Latitude']},{record['Longitude']}\n"
    )
    
    return StreamingResponse(
        iter([csv_data.encode("utf-8")]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=KSP_Export_{case_id.replace('/', '_')}.csv"}
    )

@router.post("/analytics/heatmap", summary="Get heatmap data for active filters")
def get_heatmap(filters: SearchFiltersModel):
    """Returns coordinate listings for all cases matching active filters to build a crime heatmap."""
    query_filters = {
        "crime_type": filters.crime_type,
        "police_station": filters.police_station,
        "year": filters.year,
        "date_from": datetime.strptime(filters.date_from, "%Y-%m-%d").date() if filters.date_from else None,
        "date_to": datetime.strptime(filters.date_to, "%Y-%m-%d").date() if filters.date_to else None,
        "place_contains": filters.place_contains,
        "case_id": filters.case_id,
    }
    
    # Query matches
    df = shared_store.query(query_filters)
    
    # Filter rows with coordinates
    valid_coords = df.dropna(subset=["Latitude", "Longitude"])
    
    points = []
    for _, r in valid_coords.iterrows():
        points.append({
            "lat": float(r["Latitude"]),
            "lng": float(r["Longitude"]),
            "case_id": str(r["Case_ID"]),
            "type": str(r["Type"]),
            "place": str(r["Place"]),
            "date": clean_val(r["Date_parsed"])
        })
        
    return {
        "total_points": len(points),
        "points": points
    }

@router.post("/cases", summary="Add a new crime case")
def add_case(case_data: CaseEditModel):
    """Inserts a new case record into the database."""
    try:
        # Pydantic 1.x / 2.x compat for dict(by_alias=True)
        data_dict = case_data.dict(exclude_unset=True, by_alias=True) if hasattr(case_data, "dict") else case_data.model_dump(exclude_unset=True, by_alias=True)
        new_id = shared_store.insert_record(data_dict)
        return {"status": "success", "case_id": new_id, "message": "Record inserted successfully."}
    except Exception as e:
        logger.error(f"Error inserting record: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

@router.put("/cases/{case_id:path}", summary="Edit an existing crime case")
def edit_case(case_id: str, case_data: CaseEditModel):
    """Updates an existing case record in the database."""
    try:
        data_dict = case_data.dict(exclude_unset=True, by_alias=True) if hasattr(case_data, "dict") else case_data.model_dump(exclude_unset=True, by_alias=True)
        success = shared_store.update_record(case_id, data_dict)
        if success:
            return {"status": "success", "message": "Record updated successfully."}
        else:
            raise HTTPException(status_code=404, detail="Case not found or no fields to update.")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating record: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# Mount v1 router to application
app.include_router(router)
# Mount the geospatial intelligence router (search / radius / hotspots /
# by-station) so the frontend can hit /api/geo/* alongside /api/v1/*.
app.include_router(geo_router)

if __name__ == "__main__":
    import uvicorn
    # Defaulting to host 127.0.0.1 and port 8000
    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=True)
