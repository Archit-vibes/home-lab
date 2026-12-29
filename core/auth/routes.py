"""The unlock and enrolment routes of contracts section 7."""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Literal

import numpy as np
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict
from starlette.datastructures import State

from core import audio, images
from core.auth import attempts, notice_keys, pin, profiles, sessions
from core.context import SafeLogger, iso_utc
from core.errors import ApiError
from core.models import Embedding, FaceError, FaceModel, ModelUnavailable, run

router = APIRouter()
ENROLMENT_MINUTES = 10
MIN_SPEECH_SECONDS = 1.0
WRONG_PIN = "That PIN is not right."
NO_PIN = "No PIN is set yet. Set one on the server with: python -m core.auth.set_pin"
PIN_LOCKED = "Too many wrong PINs. Try again later."
FACE_LOCKED = "Too many tries with your face. Use your PIN, or try again later."
NOT_RECOGNISED = "I don't recognise that face. Try again, or use your PIN."
NO_FACE_SET_UP = "No face is set up yet. Use your PIN."
NO_FACE_MODEL = "Face unlock is not available. Use your PIN."


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class PinBody(_Body):
    pin: str


class EnrolBody(_Body):
    kind: Literal["face", "voice"]
    pin: str


@dataclass
class Enrolment:
    """Numbers only: each sample's bytes are dropped once embedded (R-081)."""

    id: str
    kind: Literal["face", "voice"]
    started: datetime
    samples: list[tuple[Embedding, str]] = field(default_factory=list)  # (embedding, source)


async def _check_pin(state: State, typed: str) -> None:
    """Returns for the right PIN. Every other outcome raises; used by unlock and by starting an enrolment."""
    if not pin.is_pin_shaped(typed):
        raise ApiError("bad_request", "A PIN is digits only.")
    config = state.settings.config.pin
    log = SafeLogger()
    async with state.pin_lock:
        row = await state.db.fetch_one("SELECT value FROM settings WHERE key = ?", (pin.PIN_KEY,))
        if not row:
            raise ApiError("no_match", NO_PIN)
        if not await attempts.take(state.db, state.clock, "pin", config.max_attempts, config.lock_minutes):
            raise ApiError("pin_locked", PIN_LOCKED)
        if not await asyncio.to_thread(pin.matches, typed, row["value"]):
            log.warning("pin_refused")
            raise ApiError("no_match", WRONG_PIN)
        await attempts.clear(state.db, "pin")


def _secure(request: Request) -> bool:
    return request.headers.get("origin", "").startswith("https://")


async def _unlock(request: Request, response: Response) -> dict[str, bool]:
    state = request.app.state
    device = "phone" if "Mobi" in request.headers.get("user-agent", "") else "laptop"
    token = await sessions.create(state.db, state.clock, state.settings.config.session.idle_minutes, device)
    response.set_cookie(
        sessions.COOKIE,
        token,
        max_age=sessions.COOKIE_SECONDS,
        path="/",
        httponly=True,
        samesite="strict",
        secure=_secure(request),
    )
    response.set_cookie(
        notice_keys.COOKIE,
        await notice_keys.issue(state.db, state.clock, request.cookies.get(notice_keys.COOKIE)),
        max_age=notice_keys.COOKIE_SECONDS,
        path="/api",
        httponly=True,
        samesite="strict",
        secure=_secure(request),
    )
    SafeLogger().info("unlocked")
    return {"unlocked": True}


def _face_model(state: State) -> FaceModel | None:
    return state.models.face if state.models else None


async def _ready(kind: str, model: object, thread: str | None = None) -> None:
    """Load a model that loads on first use, so that a missing one is known before anything is counted.

    It waits its turn on the model's own thread, unless another one is named: loading is safe on any thread.
    """
    if load := getattr(model, "load", None):
        await run(thread or ("face" if kind == "face" else "speaker"), load)


async def _face_of(model: FaceModel, data: bytes) -> Embedding:
    """The header is checked before anything decodes the image (at most 12 megapixels, JPEG only)."""
    images.jpeg_size(data)
    return await run("face", model.embed, data)


def _is_jpeg_request(request: Request) -> bool:
    return request.headers.get("content-type", "").split(";")[0].strip().lower() == "image/jpeg"


@router.get("/auth/status")
async def status(request: Request) -> dict[str, Any]:
    state = request.app.state
    settings = state.settings
    token = request.cookies.get(sessions.COOKIE)
    methods = []
    model = _face_model(state)
    if model and await profiles.load(state.db, "face", model.model_id):
        try:
            await _ready("face", model, "face-load")  # never behind a photo (BS-38)
            methods.append("face")
        except ModelUnavailable:
            pass
    if await state.db.fetch_one("SELECT 1 FROM settings WHERE key = ?", (pin.PIN_KEY,)):
        methods.append("pin")
    body: dict[str, Any] = {
        "unlocked": bool(token) and await sessions.find(state.db, state.clock, token or "") is not None,
        "methods": methods,
        "test_services": settings.secret("JARVIS_GOOGLE_BASE_URL") is not None,
        "clip_seconds": settings.config.limits.clip_seconds,
    }
    if settings.config.session.ask_face_on_reload:
        body["reauth_on_load"] = True
    return body


@router.post("/auth/pin")
async def unlock_with_pin(body: PinBody, request: Request, response: Response) -> dict[str, bool]:
    await _check_pin(request.app.state, body.pin)
    return await _unlock(request, response)


@router.post("/auth/face")
async def unlock_with_face(request: Request, response: Response) -> dict[str, bool]:
    state = request.app.state
    if not _is_jpeg_request(request):
        raise ApiError("bad_request", "Send one JPEG photo.")
    config = state.settings.config
    data = await request.body()
    async with state.face_lock:
        model = _face_model(state)
        if model is None:
            raise ApiError("unavailable", NO_FACE_MODEL)
        stored = await profiles.load(state.db, "face", model.model_id)
        if not stored:
            raise ApiError("no_match", NO_FACE_SET_UP)
        try:
            await _ready("face", model)
        except ModelUnavailable as exc:
            raise ApiError("unavailable", NO_FACE_MODEL) from exc
        if not await attempts.take(state.db, state.clock, "face", config.pin.max_attempts, config.pin.lock_minutes):
            raise ApiError("pin_locked", FACE_LOCKED)
        try:
            found = await _face_of(model, data)
        except (FaceError, images.ImageError) as exc:
            raise ApiError("no_match", _face_problem(exc)) from exc
        if profiles.face_score(found, stored) < config.face.cutoff:
            SafeLogger().warning("face_refused")
            raise ApiError("no_match", NOT_RECOGNISED)
        await attempts.clear(state.db, "face")
    return await _unlock(request, response)


def _face_problem(exc: FaceError | images.ImageError) -> str:
    if isinstance(exc, images.ImageError):
        return "That photo cannot be read."
    return "I see no face. Try again." if exc.faces == 0 else "I see more than one face. Only you, please."


@router.post("/auth/lock")
async def lock(request: Request, response: Response) -> dict[str, bool]:
    state = request.app.state
    await sessions.end(state.db, request.state.session.id)
    state.enrolments.pop(request.state.session.id, None)
    response.delete_cookie(sessions.COOKIE, path="/", httponly=True, samesite="strict", secure=_secure(request))
    return {"unlocked": False}


def _purge(state: State) -> None:
    oldest = state.clock.utcnow() - timedelta(minutes=ENROLMENT_MINUTES)
    for session, enrolment in list(state.enrolments.items()):
        if enrolment.started <= oldest:
            del state.enrolments[session]


def _enrolment(request: Request, id: str) -> Enrolment:
    """This session's enrolment with that id."""
    state = request.app.state
    _purge(state)
    found: Enrolment | None = state.enrolments.get(request.state.session.id)
    if not found or found.id != id:
        raise ApiError("not_found", "That set-up has ended. Start again.")
    return found


def _bounds(state: State, kind: str) -> tuple[int, int]:
    config = state.settings.config
    if kind == "face":
        return config.face.min_photos, config.face.max_photos
    return config.voice_enrol.min_clips, config.voice_enrol.max_clips


def _model(state: State, kind: str) -> Any:
    model = (state.models.face if kind == "face" else state.models.speaker) if state.models else None
    if model is None:
        raise ApiError("unavailable", f"The {kind} model is not available.")
    return model


@router.post("/enroll")
async def start_enrolment(body: EnrolBody, request: Request) -> dict[str, Any]:
    state = request.app.state
    try:
        await _ready(body.kind, _model(state, body.kind))
    except ModelUnavailable as exc:
        raise ApiError("unavailable", f"The {body.kind} model is not available.") from exc
    await _check_pin(state, body.pin)
    _purge(state)
    enrolment = Enrolment(secrets.token_urlsafe(16), body.kind, state.clock.utcnow())
    state.enrolments[request.state.session.id] = enrolment  # replaces an earlier one
    low, high = _bounds(state, body.kind)
    return {"id": enrolment.id, "min": low, "max": high}


async def _voice_of(state: State, model: Any, data: bytes, mime: str) -> Embedding:
    limit = state.settings.config.limits.clip_seconds + 1
    try:
        sound = await asyncio.to_thread(audio.decode, data, mime, limit)
    except audio.TooLong as exc:
        raise ApiError("too_large", "That clip is too long.") from exc
    except audio.AudioError as exc:
        raise ApiError("bad_request", "That clip cannot be read.") from exc
    if await asyncio.to_thread(audio.speech_seconds, sound) < MIN_SPEECH_SECONDS:
        raise ApiError("bad_request", "I heard less than a second of speech. Try again.")
    try:
        embedding: Embedding = await run("speaker", model.embed, sound)
    except ValueError as exc:
        raise ApiError("bad_request", "I could not use that clip. Try again.") from exc
    return embedding


@router.post("/enroll/{id}/sample")
async def sample(id: str, request: Request) -> dict[str, int]:
    state = request.app.state
    enrolment = _enrolment(request, id)
    source = request.headers.get("x-source")
    if source not in ("phone", "laptop"):
        raise ApiError("bad_request", "Say whether this is the phone or the laptop.")
    high = _bounds(state, enrolment.kind)[1]
    full = ApiError("bad_request", "That is as many as I can use.")
    if len(enrolment.samples) >= high:
        raise full
    model = _model(state, enrolment.kind)
    data = await request.body()
    try:
        if enrolment.kind == "face":
            if not _is_jpeg_request(request):
                raise ApiError("bad_request", "Send one JPEG photo.")
            embedding = await _face_of(model, data)
        else:
            embedding = await _voice_of(state, model, data, request.headers.get("content-type", ""))
    except (FaceError, images.ImageError) as exc:
        raise ApiError("bad_request", _face_problem(exc)) from exc
    except ModelUnavailable as exc:
        raise ApiError("unavailable", f"The {enrolment.kind} model is not available.") from exc
    # Other samples may have arrived, and the set-up may have ended, while this one was worked on.
    enrolment = _enrolment(request, id)
    if len(enrolment.samples) >= high:
        raise full
    enrolment.samples.append((embedding, source))
    return {"count": len(enrolment.samples)}


async def _save(state: State, enrolment: Enrolment, model_id: str) -> None:
    """Face replaces all faces; voice replaces only the voices of the sources sampled (BL-03)."""
    now = iso_utc(state.clock.utcnow())
    sources: Sequence[str] = sorted({source for _, source in enrolment.samples})
    async with state.db.transaction() as tx:
        if enrolment.kind == "face":
            await tx.execute("DELETE FROM profiles WHERE kind = 'face'")
        else:
            for source in sources:
                await tx.execute("DELETE FROM profiles WHERE kind = 'voice' AND source = ?", (source,))
        for embedding, source in enrolment.samples:
            await tx.execute(
                "INSERT INTO profiles (kind, embedding, model, source, created_at) VALUES (?, ?, ?, ?, ?)",
                (enrolment.kind, np.asarray(embedding, dtype="<f4").tobytes(), model_id, source, now),
            )


@router.post("/enroll/{id}/finish")
async def finish(id: str, request: Request) -> dict[str, int]:
    state = request.app.state
    enrolment = _enrolment(request, id)
    low = _bounds(state, enrolment.kind)[0]
    if len(enrolment.samples) < low:
        raise ApiError("bad_request", f"I need at least {low}. Nothing is saved yet.")
    del state.enrolments[request.state.session.id]  # nothing awaited since it was found, so it is saved once
    await _save(state, enrolment, _model(state, enrolment.kind).model_id)
    SafeLogger().info("enrolled", code=enrolment.kind)
    return {"saved": len(enrolment.samples)}


@router.delete("/enroll/{id}")
async def cancel(id: str, request: Request) -> dict[str, bool]:
    _enrolment(request, id)
    del request.app.state.enrolments[request.state.session.id]
    return {"deleted": True}


def _prompts(names: Sequence[str], phrases: Sequence[str], at_least: int) -> list[str]:
    """Real commands, with every name at least once."""
    said = list(phrases) or ["what time is it"]
    count = max(at_least, len(names))
    return [f"{names[at % len(names)]}, {said[at % len(said)]}" for at in range(count)]


@router.get("/enroll/voice/prompts")
async def prompts(request: Request) -> dict[str, Any]:
    state = request.app.state
    usable = {(info.skill, info.action) for info in state.skills.actions() if info.available}
    rows = await state.db.fetch_all(
        "SELECT phrase, skill, action FROM commands WHERE deleted = 0 AND enabled = 1 ORDER BY id"
    )
    phrases = [row["phrase"] for row in rows if "{" not in row["phrase"] and (row["skill"], row["action"]) in usable]
    names = [personality.name for personality in state.personalities.all()]
    saved = {"phone": 0, "laptop": 0}
    model = state.models.speaker if state.models else None
    counts = await state.db.fetch_all(
        "SELECT source, count(*) AS n FROM profiles WHERE kind = 'voice' AND model = ? GROUP BY source",
        (model.model_id if model else "",),
    )
    for row in counts:
        if row["source"] in saved:
            saved[row["source"]] = row["n"]
    least = state.settings.config.voice_enrol.min_clips
    return {"prompts": _prompts(names, phrases, least) if names else [], "saved": saved}
