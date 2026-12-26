"""The FastAPI application."""

from __future__ import annotations

import logging
import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from core.config import Settings

log = logging.getLogger("jarvis")


def database_reads(data_dir: Path) -> bool:
    """True when `<data_dir>/jarvis.db` can be opened (created if absent) and read."""
    try:
        with closing(sqlite3.connect(data_dir / "jarvis.db", timeout=5)) as db:
            db.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except (sqlite3.Error, OSError) as exc:
        log.error("database check failed: %s", type(exc).__name__)
        return False
    return True


def create_app(settings: Settings) -> FastAPI:
    try:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        log.error("cannot create the data directory: %s", type(exc).__name__)

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    # A plain function, so FastAPI runs the blocking SQLite read off the event loop.
    @app.get("/api/health")
    def health() -> JSONResponse:
        ok = database_reads(settings.data_dir)
        body = {"status": "ok" if ok else "error", "version": settings.version}
        return JSONResponse(body, status_code=200 if ok else 503)

    # Mounted last: everything not under /api is a static file.
    if settings.web_dir.is_dir():
        app.mount("/", StaticFiles(directory=settings.web_dir, html=True), name="web")
    else:
        log.warning("web build not found; serving the API only")
    return app
