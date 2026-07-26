# KAVACH
Knowledge-based AI for Verification And Crime Handling. Intelligent Conversational AI for KSP Crime Database

> See [FIXES_README.md](FIXES_README.md) for a full list of the bugs that were found and fixed, and for
> details on how this project integrates with Zoho Catalyst.

## What to do next

This repository is prepared for a Zoho Catalyst deployment with:
- a frontend client folder at [client](client), deployed as a Catalyst **Client** component
- a FastAPI backend at [api_backend](api_backend), deployed as a Catalyst **AppSail** service
  (not an Advanced I/O function — see [FIXES_README.md](FIXES_README.md) for why)
- deployment metadata in [catalyst.json](catalyst.json) and [api_backend/app-config.json](api_backend/app-config.json)

## Project structure

- [client](client) — Vite/React frontend source directory (Catalyst Client component)
- [api_backend](api_backend) — self-contained AppSail deployment source directory
  - [api_backend/server.py](api_backend/server.py) — FastAPI app + uvicorn entrypoint
  - [api_backend/app-config.json](api_backend/app-config.json) — AppSail startup command/stack/memory
  - [api_backend/ksp_ai](api_backend/ksp_ai), [api_backend/geo_intelligence](api_backend/geo_intelligence) —
    bundled copies of the chatbot/NLP and geospatial modules (AppSail only deploys the contents of its
    source directory, so these need to live inside `api_backend/` for a deploy to work)
- [ksp_ai](ksp_ai), [geo_intelligence](geo_intelligence) — the same modules again, at the project root; this
  is where local development/tests should happen (see "Known duplication" in FIXES_README.md)
- [scripts](scripts) — migration and maintenance scripts
- [catalyst.json](catalyst.json) — Catalyst project-level configuration (client component)
- [requirements.txt](requirements.txt) — Python dependencies
- [requirements-dev.txt](requirements-dev.txt) — extra dependencies needed only to run the test suite
- [api_backend/requirements.txt](api_backend/requirements.txt) — same dependencies, bundled for AppSail deploy

## 1. Install prerequisites

Make sure you have:
- Python 3.11+ installed
- Node.js and npm installed
- The Zoho Catalyst CLI installed (`npm install -g zcatalyst-cli`)

Install Python dependencies:

```bash
pip install -r requirements.txt
# add -r requirements-dev.txt as well if you want to run the test suite
```

Install frontend dependencies:

```bash
cd client
npm install
```

## 2. Run locally

Start the backend (binds to 0.0.0.0:8000 by default; set `RELOAD=true` for autoreload during development):

```bash
RELOAD=true python api_backend/server.py
```

Start the frontend:

```bash
cd client
npm run dev
```

The frontend will usually run on http://localhost:5173 and the backend on http://127.0.0.1:8000.

## 3. Build the frontend for deployment

```bash
cd client
npm run build
```

## 4. Deploy to Zoho Catalyst

This project has two Catalyst components:

- **Client**: the built `client/` frontend, deployed as a Catalyst Client component.
- **AppSail**: the `api_backend/` FastAPI service, deployed as a Catalyst-managed Python AppSail runtime
  (see [FIXES_README.md](FIXES_README.md) for why this is AppSail rather than an Advanced I/O function).

The first time you deploy from this directory, associate it with your Catalyst project and register the
AppSail service (this fills in the CLI/project-specific parts of `catalyst.json` and `api_backend/app-config.json`,
such as `buildPath` and your project ID, which can't be hardcoded ahead of time):

```bash
catalyst login
catalyst init                 # link this directory to your Catalyst project
catalyst appsail:add          # point it at ./api_backend, confirm the values in api_backend/app-config.json
```

After that, deploy normally:

```bash
catalyst deploy
```

## 5. Environment variables

Set these in the AppSail service's environment settings (or in `api_backend/app-config.json`'s
`env_variables`) rather than hardcoding them:
- `ALLOWED_ORIGINS` — comma-separated list of the frontend origin(s) allowed to call the API
- `SESSION_TTL_SECONDS` — how long an idle chat session is kept in memory before eviction

`X_ZOHO_CATALYST_LISTEN_PORT` is set automatically by Catalyst AppSail; you don't need to configure it.

## 6. Troubleshooting

- If Python imports fail, verify that dependencies are installed with `pip install -r requirements.txt`
  (and `-r requirements-dev.txt` if you're running tests).
- If the frontend cannot reach the backend, check `VITE_API_BASE_URL` in the frontend build/environment
  and `ALLOWED_ORIGINS` on the backend.
- If deployment fails, confirm the Catalyst CLI is logged in, that the project root contains
  [catalyst.json](catalyst.json), and that `api_backend/app-config.json` has a valid `buildPath` (set by
  `catalyst appsail:add`).
- If PDF/Excel export requests 500, double check `reportlab` and `openpyxl` installed from
  `requirements.txt` — see [FIXES_README.md](FIXES_README.md).
