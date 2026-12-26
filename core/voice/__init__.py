"""Speech: the wave 1 stub. Clips are refused and nothing is spoken (contracts section 8)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime
from typing import TYPE_CHECKING

from fastapi import APIRouter
from starlette.datastructures import State

from core.auth import Session
from core.config import Settings
from core.models import SpeechToText, Synthesiser

if TYPE_CHECKING:
    from core.pipeline import CommandResult

router = APIRouter()
SendAudio = Callable[[int, bool, bytes], Awaitable[None]]  # seq, filler, wav


class ClipError(Exception):
    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message)
        self.code = code  # "bad_request" | "too_large"
        self.message = message


class VoiceGateway:
    async def clip(self, data: bytes, mime: str, session: Session, recorded_at: datetime) -> CommandResult:
        raise ClipError("bad_request", "Voice is not set up yet.")

    async def speak(self, result: CommandResult, send: SendAudio) -> None:
        """Say nothing: the text stands."""


def load_models(settings: Settings) -> tuple[SpeechToText, Mapping[str, Synthesiser]]:
    return None, {}  # type: ignore[return-value]  # no models until wave 2


def create_gateway(state: State) -> VoiceGateway:
    return VoiceGateway()
