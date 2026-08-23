# KAVACH — Bug Fixes

This document records what was reviewed and what was fixed in this codebase. It's meant to be read
alongside the diffs — every fix below is also called out with a `BUG FIX:` comment at the point in the
code where it was made.

Note: this project previously targeted a Zoho Catalyst deployment (Advanced I/O function / AppSail). That
integration has been removed — the backend is now a plain FastAPI + uvicorn service you can deploy
anywhere (container, VM, PaaS, etc.), and the frontend is a plain static build. See `README.md` for the
current run/deploy instructions.

## How this was reviewed

- Every `.py` file in the project was compiled (`python -m py_compile`) to catch syntax errors — none found.
- `api_backend/server.py`, `server.py`, `geo_intelligence/geo_router.py`, and the request/response path
  from the frontend (`client/src/services/apiConfig.ts`) were read end-to-end.
- `requirements.txt` / `api_backend/requirements.txt` were cross-checked against every `import` actually
  used in the codebase and in the test suite.

## 1. Removed the broken `functions/` directory

The zip contained a full second copy of `api_backend/` under `functions/api_backend/` — byte-for-byte
identical, roughly doubling the repo's size for no functional benefit. It's been deleted. If you want to
see it, it's still in your original upload.

## 2. Missing dependencies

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
  they're kept out of the production dependency set rather than bloating the deployed environment.

## 3. README claimed files that didn't exist / described a Catalyst deployment that's no longer used

The original `README.md` referenced Catalyst-specific files (`catalyst.json`, `catalyst-config.json`,
`app-config.json`) and undeployed data directories (`data/`, `api_backend/data/`). `README.md` has been
rewritten to describe the actual project layout and a generic (non-Catalyst) run/deploy flow.

## 4. Known duplication that was intentionally left in place

`api_backend/ksp_ai/` and `api_backend/geo_intelligence/` are duplicates of the top-level `ksp_ai/` and
`geo_intelligence/` packages (confirmed identical, modulo `__pycache__`). This looks like the same mistake
as the `functions/` copy above, but it isn't: `api_backend/` is meant to be a self-contained deployment
source directory — some hosts (container builds, PaaS buildpacks) only see the contents of that one
directory, with no visibility into sibling folders at the project root. `api_backend/server.py` adds
`api_backend/` itself to `sys.path` before importing `ksp_ai`/`geo_intelligence`, so the nested copies are
what actually run when `api_backend/` is deployed as its own directory; the root-level copies are what you
get when you `pip install -r requirements.txt` and hack on the code locally, and what `ksp_ai/cli.py` and
`scripts/migrate_to_sqlite.py` use directly.

This is a real maintenance hazard — a fix made only in the root copy will not ship — so it's worth calling
out explicitly. It wasn't restructured further in this pass because doing so touches how every module in
the project resolves its imports, which is a bigger, riskier change. If you want it resolved properly, the
cleanest options are: (a) make `api_backend/ksp_ai` and `api_backend/geo_intelligence` symlinks to the root
packages and have your deploy step materialize real copies at build time, or (b) add a small
`scripts/sync_backend_source.py` that copies root → `api_backend/` as an explicit pre-deploy step, and run
it in CI before building your deployment artifact.

## 5. Other things checked and found clean

- No syntax errors anywhere in the tree (`py_compile` on every `.py` file).
- No bare `except:` clauses, `== None` comparisons, or mutable-default-argument bugs in the reviewed code.
- Session handling (`get_chatbot`, `_evict_expired_sessions`, the `session_id` format check) is sound —
  TTL eviction, invalid-ID rejection, and new-session creation all look correct.
- CORS configuration correctly avoids the `allow_origins="*"` + `allow_credentials=True` combination that
  browsers reject.
- `client/src/services/apiConfig.ts` already centralizes the API base URL correctly (a prior fix, by the
  look of its comments) — nothing further needed there.
