"""The FastAPI application."""

from __future__ import annotations

import asyncio
import os
import sqlite3
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager, closing

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from core import auth, commands, dashboard, notices, routes, voice, ws
from core.config import Settings
from core.context import Clock, HttpClient, SafeLogger
from core.db import FILE_NAME, Database
from core.db.migrate import CORE_MIGRATIONS, connect, migrate
from core.errors import ApiError, error_response
from core.logs import configure_logging
from core.matcher import Matcher
from core.middleware import Checks
from core.models import Models
from core.personalities import KNOWN, Personalities, known_ids
from core.personalities.loader import installed_names
from core.pipeline import Pipeline
from core.skills import Skills, events
from core.skills.api import SkillError
from core.skills.loader import Skill, load_skills


def database_reads(settings: Settings, log: SafeLogger) -> bool:
    """True when `<data_dir>/jarvis.db` can be opened (created if absent) and read."""
    try:
        with closing(sqlite3.connect(settings.data_dir / FILE_NAME, timeout=5)) as db:
            db.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except (sqlite3.Error, OSError) as exc:
        log.exception("database_check_failed", exc)
        return False
    return True


def _prepare(settings: Settings, log: SafeLogger) -> tuple[list[Skill], bool] | None:
    """Migrate core and load the skills (see `load_skills`). None without a usable database: only health answers.

    A database newer than the code raises, so the app refuses to start.
    """
    try:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        connection = connect(settings.data_dir / FILE_NAME)
    except (sqlite3.Error, OSError) as exc:
        log.exception("database_unusable", exc)
        return None
    with closing(connection):
        migrate(connection, "core", CORE_MIGRATIONS)
        row = connection.execute("SELECT value FROM settings WHERE key = ?", (KNOWN,)).fetchone()
        known = known_ids(row[0] if row else None)
        stored = commands.first_words_of(phrase for (phrase,) in connection.execute(commands.LIVE_PHRASES))
        rules = settings.config.personalities
        names = installed_names(settings.personalities_dir, known, rules.name_similarity, stored, rules.default)
        return load_skills(settings.skills_dir, connection, log, settings.config.limits.phrase_chars, names)


class _Static(StaticFiles):
    def lookup_path(self, path: str) -> tuple[str, os.stat_result | None]:
        try:
            return super().lookup_path(path)
        except (OSError, ValueError):  # too long, or holding a null byte
            return "", None


@asynccontextmanager
async def _services(app: FastAPI, loaded: Sequence[Skill], log: SafeLogger) -> AsyncIterator[None]:
    """Everything that needs the event loop: started before serving, closed after."""
    state = app.state
    settings: Settings = state.settings
    config, clock = settings.config, state.clock
    db = await Database.open(settings.data_dir / FILE_NAME)
    http = HttpClient(config.outbound_timeout_s)
    scheduler = AsyncIOScheduler(timezone=clock.zone)
    try:
        personalities = Personalities(db, settings.personalities_dir, config.personalities.default)
        skills = Skills(loaded, db=db, settings=settings, clock=clock, http=http, log=log, personalities=personalities)
        stored = await commands.first_words(db)  # before seeding: only an earlier start's phrases refuse a name
        await commands.seed(db, loaded, log)
        matcher = Matcher(db, skills, config.match, config.limits.phrase_chars)
        await matcher.reload()
        await personalities.load(config.personalities.name_similarity, stored, log)
        pipeline = Pipeline(
            db=db,
            clock=clock,
            config=config,
            skills=skills,
            matcher=matcher,
            personalities=personalities,
            log=log,
        )
        state.db, state.personalities, state.skills = db, personalities, skills
        state.matcher, state.pipeline = matcher, pipeline
        auth.init(state)
        state.voice = voice.create_gateway(state)
        events.schedule(scheduler, skills, personalities, db, clock)
        dashboard.schedule(scheduler, state)
        scheduler.start()
        state.ready = True
        warming = asyncio.create_task(state.voice.warm())  # set lines as audio, without holding up the start
        try:
            yield
        finally:
            state.ready = False
            warming.cancel()
            await asyncio.wait([warming])
            scheduler.shutdown(wait=False)
            await asyncio.sleep(0)  # the scheduler stops on the next turn of the loop
            await pipeline.close()
    finally:
        await http.close()
        await db.close()


async def _api_error(request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, ApiError):
        return error_response(exc.code, exc.message)
    if isinstance(exc, SkillError):
        return error_response("bad_request", exc.message)
    if isinstance(exc, HTTPException):
        code = "not_found" if exc.status_code == 404 else "bad_request"
        body = {"error": {"code": code, "message": str(exc.detail)}}
        return JSONResponse(body, status_code=exc.status_code, headers=exc.headers)
    return error_response("bad_request", "That request is not valid.")  # never echo what was sent


def create_app(settings: Settings, models: Models | None = None, clock: Clock | None = None) -> FastAPI:
    configure_logging()
    log = SafeLogger()
    if settings.secret("JARVIS_GOOGLE_BASE_URL"):
        log.warning("google_base_url_replaced_by_test_service")
    prepared = _prepare(settings, log)
    loaded, migrated = prepared or ([], False)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if prepared is None:
            yield
            return
        try:
            async with _services(app, loaded, log):
                yield
        except Exception as exc:
            log.exception("start_or_stop_failed", exc)  # the server's own log drops the message and frames
            raise

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.settings = settings
    app.state.models = models
    app.state.clock = clock or Clock(settings.config.timezone)
    app.state.ready = False
    app.add_middleware(Checks, settings=settings, log=log)
    for error in (ApiError, SkillError, HTTPException, RequestValidationError):
        app.add_exception_handler(error, _api_error)

    # A plain function, so FastAPI runs the blocking SQLite read off the event loop.
    @app.get("/api/health")
    def health() -> JSONResponse:
        ok = app.state.ready and migrated and database_reads(settings, log)
        body = {"status": "ok" if ok else "error", "version": settings.version}
        return JSONResponse(body, status_code=200 if ok else 503)

    for module in (routes, ws, auth, voice, dashboard, notices):
        app.include_router(module.router, prefix="/api")
    for skill in loaded:
        if skill.router:
            app.include_router(skill.router, prefix=f"/api/skills/{skill.name}")

    # Mounted last: everything not under /api is a static file.
    if settings.web_dir.is_dir():
        app.mount("/", _Static(directory=settings.web_dir, html=True), name="web")
    else:
        log.warning("web_build_not_found_serving_api_only")
    return app
