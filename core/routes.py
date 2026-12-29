"""The routes wave 1 builds besides health: command, confirm and personalities (contracts section 7)."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict

from core.auth import sessions
from core.errors import ApiError
from core.pipeline import ConfirmationNotFound, Pipeline, locks
from core.text import encodable

router = APIRouter()


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class CommandBody(_Body):
    text: str


class ConfirmBody(_Body):
    id: str
    answer: Literal["yes", "no"]


class ActiveBody(_Body):
    id: str


@router.post("/command")
async def command(body: CommandBody, request: Request) -> dict[str, Any]:
    state = request.app.state
    if len(body.text) > state.settings.config.limits.text_chars:
        raise ApiError("too_large", "That is too long.")
    if encodable(body.text) != body.text:
        raise ApiError("bad_request", "That text has a broken character in it.")
    pipeline: Pipeline = state.pipeline
    result = await pipeline.run_text(body.text, source="typed", session=request.state.session)
    if locks(result):
        await sessions.end(state.db, request.state.session.id)
        state.enrolments.pop(request.state.session.id, None)
    return result.to_json()


@router.post("/confirm")
async def confirm(body: ConfirmBody, request: Request) -> dict[str, Any]:
    try:
        pipeline: Pipeline = request.app.state.pipeline
        result = await pipeline.answer(body.id, body.answer == "yes", session=request.state.session)
    except ConfirmationNotFound as exc:
        raise ApiError("not_found", "That question has expired.") from exc
    return result.to_json()


@router.get("/personalities")
async def personalities(request: Request) -> dict[str, Any]:
    registry = request.app.state.personalities
    items = [{"id": p.id, "name": p.name, "theme": p.theme, "voice_engine": p.voice_engine} for p in registry.all()]
    return {"active": (await registry.active()).id, "items": items}


@router.put("/personalities/active")
async def set_active(body: ActiveBody, request: Request) -> dict[str, str]:
    try:
        await request.app.state.personalities.set_active(body.id)
    except KeyError as exc:
        raise ApiError("not_found", "No such personality.") from exc
    return {"active": body.id}


@router.get("/personalities/{id}/avatar")
async def avatar(id: str, request: Request) -> FileResponse:
    path = request.app.state.personalities.avatar(id)
    if path is None:
        raise ApiError("not_found", "No such personality.")
    return FileResponse(path, media_type="image/png")
