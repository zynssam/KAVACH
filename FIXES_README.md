# KAVACH — Bug Fixes & Zoho Catalyst Integration

This document records what was reviewed, what was actually broken, and what changed. It's meant to be
read alongside the diffs — every fix below is also called out with a `BUG FIX:` comment at the point in
the code where it was made.

## How this was reviewed

- Every `.py` file in the project was compiled (`python -m py_compile`) to catch syntax errors — none found.
- `api_backend/server.py`, `server.py`, `geo_intelligence/geo_router.py`, and the request/response path
  from the frontend (`client/src/services/apiConfig.ts`) were read end-to-end.
- `requirements.txt` / `api_backend/requirements.txt` were cross-checked against every `import` actually
  used in the codebase and in the test suite.
- The Zoho Catalyst documentation (docs.catalyst.zoho.com) was consulted directly for the Python Advanced
  I/O function contract, the AppSail deployment model, and the `catalyst.json` / `app-config.json` schemas,
  since getting deployment config right requires matching Catalyst's actual API rather than guessing.

## 1. The Catalyst integration didn't match Catalyst's actual API (critical)

The previous `api_backend/server.py` ended with:

```python
def handler(req, res):
    ...
def main(req, res):
    return handler(req, res)
```

This was written to look like a "Zoho Catalyst Advanced I/O function" adapter, but it doesn't match how
Catalyst actually invokes a Python function. Catalyst's real Python Advanced I/O contract is a
**single-argument** handler that receives a Flask `Request` and returns a Flask-style response:

```python
from flask import Request, make_response, jsonify
def handler(request: Request):
    ...
```

Beyond the signature mismatch, the adapter had three separate correctness bugs baked into it:

- **Query strings were silently dropped.** `path = path.split("?", 1)[0]` discarded everything after `?`
  before forwarding the request. Most of this API's GET routes are driven entirely by query parameters —
  `/api/v1/cases/search?q=...&limit=...`, `/api/geo/search?place=...`, `/api/geo/radius`, etc. — so every
  one of them would have silently ignored its filters and returned unfiltered/empty results once deployed.
- **Binary responses were corrupted.** Every response was written out via `response.text`, which decodes
  the body as text. `/cases/{id}/export/pdf` and `/cases/{id}/export/excel` return raw PDF/XLSX bytes, so
  those downloads would come back as mangled, unreadable files.
- **It would have crashed on the very first request.** The adapter opened a fresh
  `fastapi.testclient.TestClient` per request, which requires the `httpx` package — never listed in
  `requirements.txt` (see §3). In a clean install this raises `ImportError` immediately.
- The `"/", "/health", "/api/health"` shortcut only existed inside this now-removed function, so a health
  check only worked if traffic happened to go through this exact code path — it was never reachable through
  the FastAPI `app` object itself.

**Why the fix isn't "patch the adapter":** this backend is a stateful, multi-route FastAPI service
(in-memory chat sessions with TTL eviction, a streaming chat endpoint, binary file downloads). That's not
what Catalyst Advanced I/O functions are designed for — they're meant for small, single-purpose,
short-lived request handlers. **Catalyst AppSail** is the component built for hosting an existing web
server: you give it a startup command, it runs your app, and it proxies HTTP straight through to whatever
port you're listening on. No request/response translation layer is needed at all.

What changed:
- Removed `handler()` / `main()` entirely.
- Added real `@app.get("/")`, `@app.get("/health")`, `@app.get("/api/health")` routes directly on the
  FastAPI `app`, so health checks work identically locally, under plain `uvicorn`, and once deployed.
- Fixed the `if __name__ == "__main__":` block (previously `host="127.0.0.1"`, `reload=True`
  unconditionally — unreachable from outside a container, and `reload` has no place in a deployed
  instance) to bind `0.0.0.0` and read the port from `X_ZOHO_CATALYST_LISTEN_PORT` (the environment
  variable Catalyst AppSail actually sets), falling back to `PORT` or `8000` for other hosts.
- Added `api_backend/app-config.json` (AppSail's deployment config: startup command, Python stack,
  memory, env vars) and root `catalyst.json` (registers the `client/` component).
- Updated `server.py` at the project root, which previously re-exported the now-deleted `handler`.

**One thing this repo can't do for you:** `api_backend/app-config.json`'s `buildPath` and part of
`catalyst.json`'s configuration are filled in by the Catalyst CLI based on your local machine and your
Catalyst project ID — they can't be hardcoded into a template ahead of time. Run `catalyst init` and
`catalyst appsail:add` as described in `README.md` §4 to complete that association; the CLI will update
these files in place rather than overwriting your other settings.

## 2. Removed the broken `functions/` directory

The zip contained a full second copy of `api_backend/` under `functions/api_backend/` — byte-for-byte
identical, including the same broken `handler`/`main` adapter, roughly doubling the repo's size for no
functional benefit (nothing referenced `functions/` as an active deployment target once AppSail is used
instead of Advanced I/O). It's been deleted. If you want to see it, it's still in your original upload.

## 3. Missing dependencies

Cross-checking every `import` in the codebase against `requirements.txt`:

| Package | Used by | Problem |
|---|---|---|
| `reportlab` | `api_backend/server.py`, `/cases/{id}/export/pdf` | Not listed anywhere. In a clean environment (i.e. one that only installs `requirements.txt`), that endpoint raises `ImportError` → 500 on every call. |
| `httpx` | `fastapi.testclient.TestClient`, used in `geo_intelligence/tests/test_geo_query.py` | Not listed anywhere. Starlette's `TestClient` requires `httpx` to be installed separately; without it, that test file fails to even import. |
| `pytest` | Both test suites (`geo_intelligence/tests/`, `ksp_ai/tests/`) | Not listed anywhere, so the test suite couldn't be run in a fresh clone at all. |

Fixed by:
- Adding `reportlab==4.2.2` to `requirements.txt` and `api_backend/requirements.txt` (it's a runtime
  dependency of the deployed service, so it belongs in both).
- Adding a new `requirements-dev.txt` with `pytest==8.3.2` and `httpx==0.27.2` — these are test-only, so
  they're kept out of the production/AppSail dependency set rather than bloating the deployed environment.

## 4. README claimed files that didn't exist

The original `README.md` referenced `catalyst.json`, `catalyst-config.json`, `data/`, and
`api_backend/data/` as if they were already part of the repository. None of them existed in the zip.
`README.md` has been corrected to describe the actual (now-fixed) project layout, and to document the
AppSail-based deployment flow instead of the old, incorrect `catalyst deploy`-from-scratch instructions.

## 5. Known duplication that was intentionally left in place

`api_backend/ksp_ai/` and `api_backend/geo_intelligence/` are duplicates of the top-level `ksp_ai/` and
`geo_intelligence/` packages (confirmed identical, modulo `__pycache__`). This looks like the same mistake
as the `functions/` copy above, but it isn't: `api_backend/` is the AppSail **source directory**, and
AppSail only bundles the contents of that one directory when it deploys — it has no visibility into
sibling folders at the project root. `api_backend/server.py` adds `api_backend/` itself to `sys.path`
before importing `ksp_ai`/`geo_intelligence`, so the nested copies are what actually run in production;
the root-level copies are what you get when you `pip install -r requirements.txt` and hack on the code
locally, and what `ksp_ai/cli.py` and `scripts/migrate_to_sqlite.py` use directly.

This is a real maintenance hazard — a fix made only in the root copy will not ship — so it's worth calling
out explicitly rather than silently leaving it. It wasn't restructured further in this pass because doing
so touches how every module in the project resolves its imports, and that's a bigger, riskier change than
"check for bugs and fix the Catalyst config." If you want it resolved properly, the cleanest options are:
(a) make `api_backend/ksp_ai` and `api_backend/geo_intelligence` symlinks to the root packages and have
your deploy step materialize real copies at bundle time, or (b) add a small `scripts/sync_appsail_source.py`
that copies root → `api_backend/` as an explicit pre-deploy step (there's already a `scripts` hook in
`api_backend/app-config.json` you could wire this into).

## 6. Other things checked and found clean

- No syntax errors anywhere in the tree (`py_compile` on every `.py` file).
- No bare `except:` clauses, `== None` comparisons, or mutable-default-argument bugs in the reviewed code.
- Session handling (`get_chatbot`, `_evict_expired_sessions`, the `session_id` format check) is sound —
  TTL eviction, invalid-ID rejection, and new-session creation all look correct.
- CORS configuration correctly avoids the `allow_origins="*"` + `allow_credentials=True` combination that
  browsers reject.
- `client/src/services/apiConfig.ts` already centralizes the API base URL correctly (a prior fix, by the
  look of its comments) — nothing further needed there.
