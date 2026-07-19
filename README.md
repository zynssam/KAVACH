# KAVACH — Knowledge-based AI for Verification And Crime Handling

**Intelligent Conversational AI for KSP Crime Database**

A production-ready, backend-only AI system that enables Karnataka State Police officers to query, analyze, and explore crime records using natural language. Built with a hybrid NLU pipeline (rule-based + LLM fallback), multi-turn conversational memory, and hallucination-proof response generation.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Setup & Installation](#setup--installation)
- [Running the Server](#running-the-server)
- [API Documentation (/docs)](#api-documentation-docs)
- [API Endpoints](#api-endpoints)
- [Running Tests](#running-tests)
- [CLI Demo](#cli-demo)
- [Conversation Flow](#conversation-flow)
- [NLU Strategy](#nlu-strategy)
- [Hallucination Prevention](#hallucination-prevention)
- [Supported Intents](#supported-intents)
- [Entities Extracted](#entities-extracted)
- [Integrating a Real Backend](#integrating-a-real-backend)
- [Configuration](#configuration)
- [Known Limitations](#known-limitations)

---

## Overview

KAVACH is a backend-only crime intelligence assistant. It provides:

- **Natural language search** — Officers type queries like "Show robbery cases in Jayanagar" and get structured results
- **Multi-turn conversations** — Refinements like "Only in 2018" preserve prior search context
- **Crime analytics** — Breakdowns by crime type, station, and year
- **Trend analysis** — Year-over-year direction detection
- **Hotspot identification** — Top stations by crime volume
- **Case summarization** — Detailed view of individual FIRs
- **Similar case discovery** — Finds cases matching the same type and station
- **Typo correction** — Fuzzy matching against real dataset vocabulary (e.g., "Jaynagar" → "Jayanagar")

The system runs against the `South Crime Details.xlsx` dataset (9,241 crime records across 16 police stations in South Bengaluru, 2015–2019).

---

## Architecture

```
                    ┌─────────────────────┐
                    │   FastAPI Server    │
                    │   (server.py)       │
                    │   /docs → Swagger   │
                    └─────────┬───────────┘
                              │
                    ┌─────────▼───────────┐
                    │   KSPChatbot        │
                    │   (chatbot.py)      │
                    └─────────┬───────────┘
                              │
         ┌────────────────────┼────────────────────┐
         │                    │                    │
  ┌──────▼──────┐   ┌────────▼────────┐   ┌──────▼──────┐
  │  NLU Layer  │   │  Query Engine   │   │  Response   │
  │  (nlu/)     │   │  (query_engine/)│   │  (response/)│
  └──────┬──────┘   └────────┬────────┘   └─────────────┘
         │                    │
  ┌──────▼──────┐   ┌────────▼────────┐
  │  Memory     │   │  Data Store     │
  │  (memory/)  │   │  (data/)        │
  └─────────────┘   └─────────────────┘
```

---

## Project Structure

```
KAVACH/
├── server.py                   # FastAPI REST API (entry point)
├── requirements.txt            # Python dependencies
├── .env.example                # Environment variable template
├── README.md                   # This file
├── tests/
│   └── test_api.py             # API endpoint tests (pytest)
└── ksp_ai/                     # Core AI engine
    ├── chatbot.py              # KSPChatbot orchestrator
    ├── cli.py                  # Interactive terminal demo
    ├── sample_conversations.md # 22 live conversation transcripts
    ├── data/
    │   ├── South Crime Details.xlsx  # Source dataset
    │   └── data_loader.py      # CrimeDataStore: load, clean, query()
    ├── nlu/
    │   ├── lexicon.py          # Synonyms, abbreviations, misspellings
    │   ├── entities.py         # Rule-based entity extraction
    │   ├── intents.py          # Rule-based intent classifier
    │   ├── llm_fallback.py     # LLM-backed fallback for ambiguous input
    │   └── pipeline.py         # Hybrid NLU orchestrator
    ├── memory/
    │   └── session.py          # ConversationMemory / SearchContext
    ├── clarification/
    │   └── clarifier.py        # Slot checks, ambiguity resolution
    ├── query_engine/
    │   └── query_engine.py     # Search, analytics, trends, hotspots, compare
    ├── response/
    │   ├── formatter.py        # Structured response rendering
    │   └── suggestions.py      # Context-aware follow-up suggestions
    ├── prompts/
    │   ├── system_prompt.py    # KSP system prompt
    │   └── templates.py        # Reusable LLM prompt templates
    └── tests/
        └── test_chatbot.py     # Core chatbot smoke tests
```

---

## Setup & Installation

### Prerequisites

- Python 3.10+
- pip

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Environment Variables (Optional)

Copy the template and configure as needed:

```bash
cp .env.example .env
```

| Variable | Required | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | No | Enables LLM fallback for ambiguous queries and summarization |
| `HOST` | No | Server bind address (default: `127.0.0.1`) |
| `PORT` | No | Server port (default: `8000`) |

> **Note:** No API key is required for basic operation. The rule-based NLU handles the majority of queries. The LLM fallback is only used for genuinely ambiguous utterances — if no key is set, the system asks a clarifying question instead.

---

## Running the Server

```bash
python server.py
```

The server starts at `http://127.0.0.1:8000`.

---

## API Documentation (/docs)

FastAPI provides **built-in interactive API documentation** — no frontend needed:

| URL | Description |
|---|---|
| `http://127.0.0.1:8000/docs` | **Swagger UI** — Interactive API explorer. Test all endpoints directly from the browser. |
| `http://127.0.0.1:8000/redoc` | **ReDoc** — Alternative API documentation with a clean reading layout. |

Open `/docs` in your browser to test every endpoint interactively.

---

## API Endpoints

All endpoints are under the `/api/v1` prefix.

### `GET /api/v1/health`
Health check. Returns data store statistics.

### `GET /api/v1/vocab`
Returns controlled vocabularies (valid police stations, crime types, years).

### `POST /api/v1/chat`
Main conversational endpoint. Send a natural language message, get a structured response.

**Request:**
```json
{
  "message": "Show robbery cases in Jayanagar",
  "session_id": null
}
```

**Response:**
```json
{
  "session_id": "uuid-here",
  "reply": "Summary\nFound 42 matching record(s) for: Robbery in Jayanagar.\n...",
  "context": {
    "intent": "search_fir",
    "crime_type": "Robbery",
    "police_station": "Jayanagar",
    ...
  },
  "suggestions": ["Find Similar Cases", "Show Crime Hotspots", ...],
  "last_results": [...],
  "last_focused_case_id": null
}
```

### `POST /api/v1/reset`
Reset conversation memory for a session.

### `GET /api/v1/cases/timeline?case_id=KSP/SB/2018/00042`
Get investigation timeline milestones for a specific case.

### `POST /api/v1/analytics/heatmap`
Get geo-coordinate data for filtered cases (for map visualization).

---

## Running Tests

### All Tests (recommended)

```bash
# API endpoint tests
pytest tests/test_api.py -v

# Core chatbot tests
cd ksp_ai
python tests/test_chatbot.py
```

### What the Tests Cover

**API Tests** (`tests/test_api.py`):
- Health check and vocabulary endpoints
- Chat endpoint — basic search, multi-turn memory, analytics, trends, hotspots
- Case summarization and similar case discovery
- Gibberish and ambiguous input handling
- Unsupported field detection
- Session reset
- Case timeline
- Heatmap/analytics with various filters
- Swagger UI and OpenAPI schema availability

**Chatbot Tests** (`ksp_ai/tests/test_chatbot.py`):
- Multi-turn search narrowing (robbery → station)
- Typo correction (Jaynagar → Jayanagar)
- Hallucination prevention on empty results
- Clarification when required slots are missing
- Unsupported field flagged (not silently dropped)
- Case summary and similar case flow
- Gibberish does not silently repeat prior results

---

## CLI Demo

For quick interactive testing without the server:

```bash
cd ksp_ai
python cli.py
```

Type natural language queries. Type `reset` to clear conversation, `exit` to quit.

---

## Conversation Flow

Each turn follows this pipeline:

```
Officer utterance
       │
       ▼
  NLU Pipeline (nlu/pipeline.py)
  ├─ Rule-based: intent classification + entity extraction
  └─ If low confidence → LLM fallback (optional)
       │
       ▼
  Memory Update (memory/session.py)
  ├─ New search → replace context
  └─ Refinement → merge into existing context
       │
       ▼
  Clarification Check (clarification/clarifier.py)
  ├─ Missing required slot → ask a precise question
  └─ Ambiguous value → ask which one was meant
       │
       ▼
  Query Engine (query_engine/query_engine.py)
  ├─ search / analytics / trends / hotspots / compare / similar
       │
       ▼
  Response Formatter (response/formatter.py)
  └─ Summary / Key Findings / Important Details / Suggested Next Actions
```

---

## NLU Strategy

**Hybrid approach — rule-based first, LLM fallback only when needed:**

1. **Rule-based layer** (`nlu/entities.py`, `nlu/intents.py`): regex + synonym dictionary + fuzzy matching against the dataset's *real* vocabulary. Instant, free, fully auditable, and structurally incapable of extracting a value that doesn't exist in the data.

2. **LLM fallback** (`nlu/llm_fallback.py`): When rule-layer confidence is low, the utterance is escalated to a Claude API call constrained to only choose entity values from the real vocabulary. If no API key is configured, the system degrades gracefully to a clarifying question.

---

## Hallucination Prevention

Three specific mechanisms enforce factual accuracy:

1. **Zero rows → explicit message.** Empty results render as "No matching records were found," never as an error or a fabricated record.

2. **Missing column → explicit note.** If the dataset lacks a requested field (e.g., case status, suspect info), the system states "not available in the connected data source" instead of inventing or silently dropping the filter.

3. **LLM calls never generate case facts.** They only phrase or classify already-fetched rows. Every prompt template instructs "use ONLY the fields given."

---

## Supported Intents

| Intent | Description |
|---|---|
| `search_fir` | Search FIR/crime records |
| `crime_analytics` | Statistical breakdowns |
| `crime_trends` | Year-over-year trends |
| `crime_hotspots` | Top stations by volume |
| `summarize_fir` | Detailed case summary |
| `find_similar_cases` | Cases with matching type/station |
| `compare_crime_statistics` | Side-by-side comparison |
| `generate_report` | Report generation |
| `refine_search` | Narrow the active search |
| `search_suspect` | Recognized but unsupported (no data) |
| `search_officer` / `officer_lookup` | Recognized but unsupported (no data) |
| `search_vehicle` | Recognized but unsupported (no data) |
| `search_evidence` | Recognized but unsupported (no data) |
| `missing_person_search` | Recognized but unsupported (no data) |
| `wanted_criminal_lookup` | Recognized but unsupported (no data) |

Intents without backing data respond with an explicit "not available" message — they never fabricate answers.

---

## Entities Extracted

| Entity | Source | Notes |
|---|---|---|
| Crime Type | Fuzzy match against dataset vocabulary | e.g., "theft" → "Ordinary Theft" |
| Police Station | Fuzzy match against dataset vocabulary | Typo-tolerant |
| Year | Regex + vocabulary | e.g., "2018" |
| Date Range | Regex + relative phrases | "last month", "after January", explicit dates |
| Place/Landmark | Keyword match | Free-text location search |
| Case ID | Regex | KSP/SB/YYYY/NNNNN format |
| Status Filter | Keyword | Recognized but flagged as unsupported |

---

## Integrating a Real Backend

Replace `ksp_ai/data/data_loader.py`'s `CrimeDataStore` with a class exposing the same interface:

```python
class CrimeDataStore:
    self.vocab: Vocabulary          # .police_stations, .crime_types, .years
    def query(self, filters: dict) -> pandas.DataFrame
```

`filters` keys: `police_station`, `crime_type`, `year`, `date_from`, `date_to`, `place_contains`, `case_id`.

Point `query()` at the real CCTNS/eFIR REST API or SQL database. Every other module (`nlu`, `memory`, `clarification`, `query_engine`, `response`) requires no changes.

---

## Configuration

| File | Purpose |
|---|---|
| `.env` | Runtime configuration (API keys, host, port) |
| `.env.example` | Template with all available variables |
| `requirements.txt` | Python dependencies |

---

## Known Limitations

- **Dataset scope:** Only South Bengaluru data (16 stations, 2015–2019). No suspect, officer, evidence, vehicle, or status columns.
- **Language:** Rule-based NLU is English-only. Kannada/Hindi handled by LLM fallback path only.
- **Comparison:** `compare_crime_statistics` compares active filters vs. whole dataset (a full system would let officers specify both sides).
- **Unsupported intents:** Suspect, officer, vehicle, evidence, missing person, and wanted lookups are recognized but respond with "not available" — this is the correct, spec-required behavior.
