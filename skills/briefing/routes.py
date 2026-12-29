"""The automatic briefing, asked for by the page after an unlock. Separate requests, so no unlock waits for it."""

from __future__ import annotations

import base64
from dataclasses import dataclass

from fastapi import APIRouter, Depends, Request

from core.context import Context
from core.skills.api import skill_context

from .handler import claim_today, compose

router = APIRouter()


@dataclass(frozen=True)
class _Spoken:
    """What `voice.speak` reads of a result. Not fixed: its audio is never written to disk."""

    reply: str
    personality: str
    fixed: bool = False


@router.post("/due")
async def due(request: Request, ctx: Context = Depends(skill_context)) -> dict[str, str | None]:
    """The text, once a day. It is kept in memory for `/audio`."""
    if not await claim_today(ctx):
        return {"text": None}
    text = await compose(ctx)
    request.app.state.briefing = _Spoken(text, ctx.personality.id)
    return {"text": text}


@router.post("/audio")
async def audio(request: Request, ctx: Context = Depends(skill_context)) -> dict[str, list[str]]:
    """The last briefing as base64 WAVs. Empty when there is no voice: the text stands."""
    spoken: _Spoken | None = getattr(request.app.state, "briefing", None)
    wavs: list[str] = []

    async def keep(seq: int, filler: bool, wav: bytes) -> None:
        if not filler:
            wavs.append(base64.b64encode(wav).decode("ascii"))

    if spoken:
        try:
            await request.app.state.voice.speak(spoken, keep)
        except Exception as exc:
            ctx.log.exception("speech_failed", exc, skill="briefing")
    return {"audio": wavs}
