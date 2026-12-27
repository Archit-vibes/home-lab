"""Speech: spoken commands in, spoken replies out (contracts sections 8, 9 and 14)."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from fastapi import APIRouter
from starlette.datastructures import State

from core.config import Settings
from core.context import SafeLogger
from core.models import ModelUnavailable, SpeechToText, Synthesiser
from core.voice.gateway import ClipError, SendAudio, VoiceGateway
from core.voice.kokoro import Kokoro
from core.voice.stt import FasterWhisper
from core.voice.synth import Piper

__all__ = ["ClipError", "SendAudio", "VoiceGateway", "create_gateway", "load_models", "router"]

router = APIRouter()


def load_models(settings: Settings) -> tuple[SpeechToText, Mapping[str, Synthesiser]]:
    """The adapters, loaded now so the first command is not slow. A missing one is logged, never raised.

    Kokoro is the exception: it is loaded on its own thread once the app is up (`VoiceGateway.warm`).
    """
    models = Path(settings.config.models_dir)
    stt = FasterWhisper(models, settings.config.stt)
    piper = Piper(models / "piper")
    log = SafeLogger()
    for event, load in (("speech_to_text_unavailable", stt.load), ("piper_unavailable", piper.load_default)):
        try:
            load()
        except ModelUnavailable as exc:
            log.exception(event, exc)
    return stt, {"piper": piper, "kokoro": Kokoro(models / "kokoro")}


def create_gateway(state: State) -> VoiceGateway:
    return VoiceGateway(state)
