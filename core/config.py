"""Settings: `config/jarvis.yaml`, plus the few environment variables (contracts section 2)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ORIGINS = ("http://127.0.0.1:8000", "http://localhost:8000")


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class SessionConfig(_Section):
    idle_minutes: int = 20
    ask_face_on_reload: bool = False


class PinConfig(_Section):
    min_digits: int = 6
    max_attempts: int = 5
    lock_minutes: int = 15


class LimitsConfig(_Section):
    text_chars: int = 2000
    phrase_chars: int = 200
    clip_seconds: int = 30
    clip_bytes: int = 5_242_880
    image_bytes: int = 2_097_152


class MatchConfig(_Section):
    cutoff: int = 85
    margin: int = 5
    suggest_cutoff: int = 60


class ConfirmConfig(_Section):
    expires_seconds: int = 60


class PersonalitiesConfig(_Section):
    default: str = "jarvis"
    name_similarity: int = 75


class SttConfig(_Section):
    model: str = "base"
    compute_type: str = "int8"
    cpu_threads: int = 4
    beam_size: int = 1
    language: str = "en"


class VoiceCheckConfig(_Section):
    cutoff: float = 0.75
    confirm_min_seconds: float = 1.0
    timeout_s: float = 5


class FaceConfig(_Section):
    cutoff: float = 0.5
    min_photos: int = 5
    max_photos: int = 10


class VoiceEnrolConfig(_Section):
    min_clips: int = 10
    max_clips: int = 20


class BackupConfig(_Section):
    hour: int = Field(3, ge=0, le=23)
    keep: int = 14


class StatsConfig(_Section):
    interval_seconds: int = 5


def _default_skills() -> dict[str, dict[str, Any]]:
    return {
        "notes": {"read_count": 5},
        "calendar": {"calendar_id": "primary", "event_minutes": 60},
        "mail": {"max_listed": 5},
        "smarthome": {"url": "http://homeassistant:8123"},
    }


class Config(_Section):
    """The shape of `config/jarvis.yaml`. Only `skills` accepts keys core does not know."""

    timezone: str = "Asia/Kolkata"
    session: SessionConfig = SessionConfig()
    pin: PinConfig = PinConfig()
    limits: LimitsConfig = LimitsConfig()
    match: MatchConfig = MatchConfig()
    confirm: ConfirmConfig = ConfirmConfig()
    outbound_timeout_s: float = 10
    personalities: PersonalitiesConfig = PersonalitiesConfig()
    models_dir: str = "/models"
    stt: SttConfig = SttConfig()
    voice_check: VoiceCheckConfig = VoiceCheckConfig()
    face: FaceConfig = FaceConfig()
    voice_enrol: VoiceEnrolConfig = VoiceEnrolConfig()
    backup: BackupConfig = BackupConfig()
    stats: StatsConfig = StatsConfig()
    skills: dict[str, dict[str, Any]] = Field(default_factory=_default_skills)

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"unknown time zone: {value!r}") from exc
        return value


@dataclass(frozen=True)
class Settings:
    config: Config
    data_dir: Path
    skills_dir: Path
    personalities_dir: Path
    web_dir: Path
    site_origins: tuple[str, ...]
    version: str = "dev"
    env: Mapping[str, str] = field(default_factory=dict, repr=False)

    def secret(self, name: str) -> str | None:
        """The environment value of `name`, or None when unset or empty."""
        return self.env.get(name) or None


def _load_config(path: Path) -> Config:
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Config.model_validate({} if loaded is None else loaded)


def _origins(raw: str) -> tuple[str, ...]:
    origins = tuple(part.strip().rstrip("/") for part in raw.split(",") if part.strip())
    for origin in origins:
        parts = urlsplit(origin)
        if parts.scheme not in ("http", "https") or not parts.netloc or parts.path:
            raise ValueError(f"JARVIS_SITE_ORIGIN: not an origin such as https://host:port: {origin!r}")
    return origins or DEFAULT_ORIGINS


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Read settings. Raises on a missing config file, an unknown key or a wrong type."""
    env = dict(os.environ if env is None else env)
    return Settings(
        config=_load_config(Path(env.get("JARVIS_CONFIG") or ROOT / "config" / "jarvis.yaml")),
        data_dir=Path(env.get("JARVIS_DATA_DIR") or ROOT / "data"),
        skills_dir=ROOT / "skills",
        personalities_dir=ROOT / "personalities",
        web_dir=ROOT / "web" / "dist",
        site_origins=_origins(env.get("JARVIS_SITE_ORIGIN", "")),
        version=env.get("JARVIS_VERSION") or "dev",
        env=env,
    )
