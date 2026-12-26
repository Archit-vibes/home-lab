"""Entry point: `uvicorn core.main:build_app --factory --no-access-log`."""

from fastapi import FastAPI

from core import auth, voice
from core.app import create_app
from core.config import Settings, load_settings
from core.models import Models


def load_models(settings: Settings) -> Models:
    stt, synth = voice.load_models(settings)
    speaker, face = auth.load_models(settings)
    return Models(stt=stt, speaker=speaker, face=face, synth=synth)


def build_app() -> FastAPI:
    settings = load_settings()
    return create_app(settings, load_models(settings))
