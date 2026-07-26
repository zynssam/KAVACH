import os
import re
import io
import sys
import json
import time as time_module
import uuid
import logging
import asyncio
import numpy as np
import pandas as pd
from datetime import date, datetime, time
from typing import Optional, Dict, Any, List

from dotenv import load_dotenv
load_dotenv() # Load variables from .env file

from fastapi import FastAPI, APIRouter, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel, Field

# Setup path so we can import ksp_ai and geo_intelligence modules from the
# Catalyst function directory.
function_root = os.path.abspath(os.path.dirname(__file__))
for candidate in (function_root, os.path.join(function_root, "ksp_ai"), os.path.join(function_root, "geo_intelligence")):
    if candidate not in sys.path:
        sys.path.append(candidate)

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
    description="Production-ready REST API wrapping the NLU & Query engine for Karnataka State Police.",
    version="1.0.0"
)

# Configure CORS
# NOTE: allow_origins="*" combined with allow_credentials=True is rejected by
# browsers per the CORS spec and is a security smell. ALLOWED_ORIGINS should
# be set in the environment (comma-separated) to the real frontend domain(s)
# in production; it defaults to the local Vite dev server for local dev only.
_allowed_origins = [
    o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# BUG FIX: previously the only "/", "/health" and "/api/health" routes were
# a special case inside the now-removed Advanced I/O `handler()` shim below,
# which never actually ran under `uvicorn`/AppSail (see FIXES_README.md,
# "Catalyst integration"). Declaring them directly on the FastAPI app means
# health checks work the same way locally, under `uvicorn`, and once
# deployed on Catalyst AppSail.
@app.get("/", include_in_schema=False)
@app.get("/health", include_in_schema=False)
@app.get("/api/health", include_in_schema=False)
def health_check():
    return {"status": "ok", "service": "kavach-api"}

# Shared in-memory data store instance
shared_store = CrimeDataStore()

# Session memory map: session_id -> KSPChatbot
sessions: Dict[str, KSPChatbot] = {}
# Last-activity timestamp per session, used for TTL-based eviction so the
# in-memory store doesn't grow unbounded over the life of the process.
_session_last_seen: Dict[str, float] = {}
SESSION_TTL_SECONDS = int(os.environ.get("SESSION_TTL_SECONDS", 30 * 60))
_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,128}$")


def _evict_expired_sessions() -> None:
    now = time_module.monotonic()
    expired = [
        sid for sid, last_seen in _session_last_seen.items()
        if now - last_seen > SESSION_TTL_SECONDS
    ]
    for sid in expired:
        sessions.pop(sid, None)
        _session_last_seen.pop(sid, None)
    if expired:
        logger.info(f"Evicted {len(expired)} expired session(s)")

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
    _evict_expired_sessions()

    # Reject client-supplied ids that don't look like a reasonable
    # id/UUID rather than silently accepting/creating arbitrary strings
    # (which lets a client guess or reuse another session's id).
    if session_id and not _SESSION_ID_RE.match(session_id):
        raise HTTPException(status_code=400, detail="Invalid session_id format")

    if not session_id or session_id not in sessions:
        new_id = session_id or str(uuid.uuid4())
        sessions[new_id] = KSPChatbot(store=shared_store)
        logger.info(f"Created new chatbot session: {new_id}")
        _session_last_seen[new_id] = time_module.monotonic()
        return sessions[new_id], new_id

    _session_last_seen[session_id] = time_module.monotonic()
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
            "years": shared_store.vocab.years,
            "combinations": shared_store.vocab.combinations
        }
    except Exception as e:
        logger.error(f"Error reading vocabulary: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error reading vocabulary data."
        )

@router.get("/cases/search", summary="Typeahead search over case records")
def search_cases(q: str = "", limit: int = 25):
    """Returns up to `limit` case records whose Case_ID contains `q`
    (case-insensitive substring match), most recent first. Backs the
    "Find FIR by Case ID" picker in the frontend -- officers rarely have
    the exact case number memorized, so this lets them browse/filter
    instead of only being able to search by an ID they already know.
    """
    limit = max(1, min(limit, 100))
    try:
        df = shared_store.df
        q_stripped = q.strip()
        if q_stripped:
            subset = df[df["Case_ID"].astype(str).str.contains(q_stripped, case=False, na=False, regex=False)]
        else:
            subset = df

        total_matches = int(len(subset))
        subset = subset.sort_values(by=["Date_parsed"], ascending=False, na_position="last").head(limit)

        results = []
        for _, r in subset.iterrows():
            date_val = r["Date_parsed"]
            results.append({
                "case_id": clean_val(r["Case_ID"]),
                "crime_type": clean_val(r["Type"]),
                "police_station": clean_val(r["Police Station"]),
                "date": date_val.strftime("%d %b %Y") if pd.notna(date_val) else "Date unknown",
            })

        return {"results": results, "total_matches": total_matches}
    except Exception as e:
        logger.error(f"Error searching cases: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error searching case records."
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
            case_reference_intents = (Intent.SUMMARIZE_FIR, Intent.FIND_SIMILAR, Intent.OFFICER_LOOKUP)
            is_refinement = (
                intent == Intent.REFINE_SEARCH or
                intent in case_reference_intents or
                (entities.has_any() and bot.memory.context.intent is not None and intent == Intent.UNKNOWN)
            )

            # Clone context temporarily to simulate matching results count.
            # NOTE: this merge is only for the "Found N cases..." status
            # preview below -- it does not mutate bot.memory.context, so it
            # doesn't need (and must not replicate) the context.intent
            # persistence fix in chatbot.py; it's a read-only simulation.
            # RESET_FILTERS is handled by chatbot.py before any query runs,
            # so skip this preview entirely rather than running a pointless
            # full-dataset query with empty filters.
            if intent == Intent.RESET_FILTERS:
                count = 0
            else:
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
            reply = await loop.run_in_executor(None, bot.handle_turn, message, nlu_result)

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
            from geo_intelligence.geo_intent import enrich_with_map_data
            map_data = enrich_with_map_data(bot.memory.last_results, message, bot.memory.context)
            
            meta_payload = {
                "type": "metadata",
                "session_id": actual_session_id,
                "context": current_context,
                "suggestions": suggestions_list,
                "last_results": results_records,
                "last_focused_case_id": clean_val(bot.memory.last_focused_case_id),
                "map_available": map_data["map_available"],
                "map_points": map_data["map_points"]
            }
            yield f"{json.dumps(meta_payload)}\n"

        except Exception as e:
            logger.error(f"Error in stream chat: {e}", exc_info=True)
            yield f'{{"type": "error", "content": "Internal server error: {str(e)}"}}\n'

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")

@router.get("/cases/{case_id:path}/timeline", summary="Get case timelines")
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
        # No real case-management system is integrated yet, so every entry
        # below except "Incident Occurred" / "FIR Registered" is a simulated
        # placeholder, not a real investigative record. Callers/UI must not
        # render this indistinguishably from confirmed case data.
        "is_synthetic": True,
        "timeline": [
            {
                "status": "Incident Occurred",
                "date": f"{inc_date} at {inc_time}",
                "description": f"Crime committed at {place}.",
                "icon": "incident",
                "completed": True,
                "is_synthetic": False
            },
            {
                "status": "FIR Registered",
                "date": inc_date,
                "description": f"First Information Report registered at {station} Police Station.",
                "icon": "fir",
                "completed": True,
                "is_synthetic": False
            },
            {
                "status": "Officer Assigned",
                "date": assign_date,
                "description": "Placeholder: no investigating officer has been recorded for this case yet.",
                "icon": "officer",
                "completed": True,
                "is_synthetic": True
            },
            {
                "status": "Evidence Catalogued",
                "date": evidence_date,
                "description": "Placeholder: evidence cataloguing has not been recorded for this case yet.",
                "icon": "evidence",
                "completed": True,
                "is_synthetic": True
            },
            {
                "status": "Investigation Status",
                "date": "Ongoing",
                "description": f"Placeholder: no live investigation status is available yet for {station} jurisdiction.",
                "icon": "status",
                "completed": False,
                "is_synthetic": True
            }
        ]
    }

@router.get("/cases/{case_id:path}/export/pdf", summary="Export case to PDF")
def export_case_pdf(case_id: str):
    """Generates a one-page PDF case report.

    Note: this is a GET route (not POST) specifically because the frontend
    triggers the download via window.open(url, '_blank'), which always
    issues a GET request -- a POST route here would 405 and never actually
    be reachable from the UI.
    """
    # Read the case
    rows = shared_store.query({"case_id": case_id})
    if rows.empty:
        raise HTTPException(status_code=404, detail="Case not found.")

    record = rows.iloc[0]

    # Generate a real, valid PDF via reportlab instead of hand-rolling PDF
    # bytes with hardcoded /Length and xref offsets (which don't actually
    # match the real byte positions once field values vary in length).
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, 740, "KARNATAKA STATE POLICE CRIME REPORT")
    c.setFont("Helvetica", 11)
    lines = [
        f"Case ID: {case_id}",
        f"Type: {record['Type']}",
        f"Station: {record['Police Station']}",
        f"Date: {record['Date_parsed']}",
        f"Location: {record['Place']}",
        "",
        "Generated via KSP Crime Intelligence Assistant.",
    ]
    y = 715
    for line in lines:
        c.drawString(50, y, str(line))
        y -= 18
    c.showPage()
    c.save()
    buffer.seek(0)

    return StreamingResponse(
        buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=KSP_Report_{case_id.replace('/', '_')}.pdf"}
    )

@router.get("/cases/{case_id:path}/export/excel", summary="Export case to Excel")
def export_case_excel(case_id: str):
    """Generates a real .xlsx workbook for the case (not a CSV file renamed
    to .xlsx -- a CSV opens in Excel but isn't actually an Excel workbook,
    so it can't carry real formatting, multiple sheets, column widths, etc).

    GET (not POST) for the same reason as export_case_pdf above: the
    frontend downloads this via window.open(url, '_blank'), which only
    ever issues GET requests.
    """
    rows = shared_store.query({"case_id": case_id})
    if rows.empty:
        raise HTTPException(status_code=404, detail="Case not found.")

    record = rows.iloc[0]

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Case Report"

    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    label_font = Font(bold=True)

    ws.merge_cells("A1:B1")
    ws["A1"] = "KARNATAKA STATE POLICE — CASE REPORT"
    ws["A1"].font = Font(bold=True, size=13)
    ws.row_dimensions[1].height = 22

    fields = [
        ("Case ID", record["Case_ID"]),
        ("Police Station", record["Police Station"]),
        ("Crime Type", record["Type"]),
        ("Date", str(record["Date_parsed"]) if pd.notna(record["Date_parsed"]) else "Not available"),
        ("Time", str(record["Time_parsed"]) if pd.notna(record["Time_parsed"]) else "Not available"),
        ("Place", record["Place"]),
        ("Latitude", record["Latitude"] if pd.notna(record["Latitude"]) else "Not available"),
        ("Longitude", record["Longitude"] if pd.notna(record["Longitude"]) else "Not available"),
    ]

    ws.append([])  # spacer row (row 2)
    ws.append(["Field", "Value"])
    for cell in ws[3]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left")

    for label, value in fields:
        ws.append([label, value])

    for row in ws.iter_rows(min_row=4, max_row=3 + len(fields), min_col=1, max_col=1):
        for cell in row:
            cell.font = label_font

    ws.column_dimensions[get_column_letter(1)].width = 20
    ws.column_dimensions[get_column_letter(2)].width = 45

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)

    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=KSP_Export_{case_id.replace('/', '_')}.xlsx"}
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

# Mount v1 router to application
app.include_router(router)

# Mount geo router to application
from geo_intelligence.geo_router import geo_router
app.include_router(geo_router)


# ---------------------------------------------------------------------------
# BUG FIX -- Catalyst integration (see FIXES_README.md for the full writeup)
#
# This file previously ended with a `handler(req, res)` / `main(req, res)`
# pair intended as a "Zoho Catalyst Advanced I/O" adapter. That shape does
# not match how Catalyst actually invokes a Python function:
#
#   * Catalyst's Python Advanced I/O contract is a *single-argument* handler
#     `def handler(request: flask.Request)` that returns a Flask-style
#     response -- not a two-argument `(req, res)` pair with `res.write()`.
#   * The adapter rebuilt `path` with `path.split("?", 1)[0]`, which threw
#     away the query string on every request. Most of this API's GET routes
#     (`/api/v1/cases/search?q=...`, `/api/geo/search?place=...`, etc.) are
#     driven entirely by query parameters, so every one of them would have
#     silently ignored its filters in production.
#   * It funneled every response through `response.text`, which decodes the
#     body as text. The PDF and Excel export endpoints
#     (`/export/pdf`, `/export/excel`) return binary bytes, so those
#     downloads would have come back corrupted.
#   * It opened a fresh `fastapi.testclient.TestClient` (and therefore a new
#     `httpx` client + app lifespan) on *every single request*, and
#     `httpx` was never listed in requirements.txt, so this code path would
#     raise `ImportError` as soon as it actually ran.
#
# A hand-rolled request/response adapter also isn't the right tool here:
# this service is a stateful, multi-route FastAPI app (in-memory chat
# sessions, streaming responses, binary file downloads), which is exactly
# what Catalyst AppSail is for -- it hosts an ordinary Python web server
# (Flask/FastAPI/Django/etc.) as a long-running managed runtime, listening
# on the port Catalyst assigns via `X_ZOHO_CATALYST_LISTEN_PORT`. No
# request/response translation layer is needed at all: Catalyst simply
# starts this file with the command in api_backend/app-config.json and
# talks HTTP directly to the `app` object below via uvicorn.
#
# See api_backend/app-config.json and catalyst.json for the corresponding
# deployment configuration.
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("X_ZOHO_CATALYST_LISTEN_PORT") or os.environ.get("PORT", 8000))
    reload_enabled = os.environ.get("RELOAD", "false").strip().lower() == "true"
    
    # Pass the app instance directly to avoid string import path issues in container runtimes
    uvicorn.run(app, host=host, port=port, reload=reload_enabled)