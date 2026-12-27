"""Unlock: sessions, the PIN, face and the speaker check (contracts sections 7, 9 and 14)."""

from __future__ import annotations

import asyncio
from contextvars import ContextVar
from pathlib import Path

from starlette.datastructures import State

from core.auth import profiles, sessions
from core.auth.models import Resemblyzer, SFace
from core.auth.routes import router
from core.auth.sessions import Session
from core.config import Settings
from core.context import SafeLogger
from core.models import Audio, FaceModel, ModelUnavailable, SpeakerModel, run

__all__ = ["Session", "authenticate", "init", "load_models", "router", "touch", "verify_speaker"]

_state: State | None = None
last_score: ContextVar[float | None] = ContextVar("voice_score", default=None)  # of this task's check, for the log


def init(state: State) -> None:
    """Called once at start; `state` is `app.state`."""
    global _state
    _state = state
    state.pin_lock = asyncio.Lock()  # one PIN check at a time
    state.face_lock = asyncio.Lock()  # one face request at a time
    state.enrolments = {}  # by session id, in memory only


async def authenticate(token: str | None) -> Session | None:
    """Never extends the session."""
    if _state is None or not token:
        return None
    return await sessions.find(_state.db, _state.clock, token)


async def touch(session: Session) -> None:
    """Restarts the idle time."""
    if _state is not None:
        await sessions.touch(_state.db, _state.clock, session.id, _state.settings.config.session.idle_minutes)


async def verify_speaker(audio: Audio) -> bool:
    """False with no voice profile of this model. Raises when the check cannot be made: treat that as failed."""
    if _state is None:
        return False
    if not await _state.db.fetch_one("SELECT 1 FROM profiles WHERE kind = 'voice'"):
        return False
    model: SpeakerModel | None = _state.models.speaker if _state.models else None
    if model is None:
        raise ModelUnavailable("there is no speaker model")
    stored = await profiles.load(_state.db, "voice", model.model_id)
    if not stored:
        return False
    found = await run("speaker", model.embed, audio)
    cutoff: float = _state.settings.config.voice_check.cutoff
    score = profiles.voice_score(found, stored)
    last_score.set(score)
    return score >= cutoff


def load_models(settings: Settings) -> tuple[SpeakerModel, FaceModel]:
    """Never raises: a model that cannot be loaded now says so again when it is used."""
    log = SafeLogger()
    speaker, face = Resemblyzer(), SFace(Path(settings.config.models_dir))
    for name, load in (("speaker_model", speaker.load), ("face_model", face.load)):
        try:
            load()
        except ModelUnavailable:
            log.warning(f"{name}_unavailable")
        except Exception as exc:
            log.exception(f"{name}_failed_to_load", exc)
    return speaker, face
