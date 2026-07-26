"""Thin re-export so `python server.py` / `uvicorn server:app` also work
when run from the project root, not just from inside api_backend/.

BUG FIX: this used to also import and re-export `handler`, which no longer
exists -- api_backend/server.py used to define a broken Zoho Catalyst
Advanced I/O adapter under that name (see FIXES_README.md). The project now
integrates with Catalyst via AppSail, which talks to the ASGI `app` object
directly through uvicorn, so no request/response adapter is needed.
"""
from api_backend.server import app

__all__ = ["app"]
