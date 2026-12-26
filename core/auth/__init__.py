"""Session check: the wave 1 STUB, which lets everyone in (contracts section 7).

It is safe only on this machine, so `core.middleware` refuses other peers and other site origins while `IS_STUB` is
true. Wave 2 replaces this package.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Request
from starlette.datastructures import State

from core.config import Settings
from core.models import Audio, FaceModel, SpeakerModel

IS_STUB = True
router = APIRouter()


@dataclass(frozen=True)
class Session:
    id: str
    expires_at: datetime | None


async def authenticate(token: str | None) -> Session | None:
    """Never extends the session."""
    return Session("local", None)


async def touch(session: Session) -> None:
    """Restarts the idle time."""


def init(state: State) -> None:
    """Called once at start."""


async def verify_speaker(audio: Audio) -> bool:
    return False


def load_models(settings: Settings) -> tuple[SpeakerModel, FaceModel]:
    return None, None  # type: ignore[return-value]  # no models until wave 2


@router.get("/auth/status")
async def status(request: Request) -> dict[str, Any]:
    settings: Settings = request.app.state.settings
    test_services = settings.secret("JARVIS_GOOGLE_BASE_URL") is not None
    return {
        "unlocked": True,
        "methods": ["face", "pin"],
        "test_services": test_services,
        "clip_seconds": settings.config.limits.clip_seconds,
    }
