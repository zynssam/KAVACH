"""Thin re-export so `python server.py` / `uvicorn server:app` also work
when run from the project root, not just from inside api_backend/.
"""
from api_backend.server import app

__all__ = ["app"]
