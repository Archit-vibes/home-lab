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
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveFloat,
    PositiveInt,
    field_validator,
    model_validator,
)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ORIGINS = ("http://127.0.0.1:8000", "http://localhost:8000")
DEFAULT_PORTS = {"http": 80, "https": 443}
OTHER_BODY_BYTES = 64 * 1024  # a body that is neither audio nor an image


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)


class SessionConfig(_Section):
    idle_minutes: PositiveInt = 20
    ask_face_on_reload: bool = False


class PinConfig(_Section):
    min_digits: int = Field(6, ge=6)
    max_attempts: int = Field(5, ge=1, le=10)
    lock_minutes: PositiveInt = 15


class LimitsConfig(_Section):
    text_chars: PositiveInt = 2000
    phrase_chars: PositiveInt = 200
    clip_seconds: PositiveInt = 30
    clip_bytes: PositiveInt = 5_242_880
    image_bytes: PositiveInt = 2_097_152
    # What clients may hold at once (BS-25). The memory arithmetic is in docs/reports/wave-1/fix1-edge.md.
    connections: PositiveInt = 96
    header_seconds: PositiveFloat = 10  # to send a request line and headers
    body_seconds: PositiveFloat = 60  # to send a whole body
    send_seconds: PositiveFloat = 60  # a client may take nothing of what is waiting for it (BS-33)
    open_body_bytes: PositiveInt = 33_554_432  # declared size of all bodies being read or handled
    sockets: PositiveInt = 64
    open_clips: PositiveInt = 4  # recording or being transcribed
    clip_open_seconds: PositiveFloat = 90  # from clip.start to clip.end
    pending_commands: PositiveInt = 256  # started over a socket and not yet answered

    @model_validator(mode="after")
    def _room_for_one_body(self) -> LimitsConfig:
        if self.open_body_bytes < max(self.clip_bytes, self.image_bytes, OTHER_BODY_BYTES):
            raise ValueError("limits.open_body_bytes is smaller than one body may be")
        return self


class MatchConfig(_Section):
    cutoff: int = Field(85, ge=0, le=100)
    margin: int = Field(5, ge=0, le=100)
    suggest_cutoff: int = Field(60, ge=0, le=100)
    run_cutoff: int = Field(70, ge=0, le=100)  # an unclear input this close runs, if the action allows it (D-075)
    run_lead: int = Field(10, ge=0, le=100)  # and this far ahead of every other action

    @model_validator(mode="after")
    def _suggest_below_cutoff(self) -> MatchConfig:
        if self.suggest_cutoff > self.cutoff:
            raise ValueError("match.suggest_cutoff is above match.cutoff")
        return self


class ConfirmConfig(_Section):
    expires_seconds: PositiveInt = 60


class PersonalitiesConfig(_Section):
    default: str = "jarvis"
    name_similarity: int = Field(75, ge=1, le=100)


class SttConfig(_Section):
    model: str = "base"
    compute_type: str = "int8"
    cpu_threads: PositiveInt = 4
    beam_size: PositiveInt = 1
    language: str = "en"


class VoiceCheckConfig(_Section):
    cutoff: float = Field(0.65, gt=0, le=1)
    confirm_min_seconds: PositiveFloat = 1.0
    timeout_s: PositiveFloat = 5


class FaceConfig(_Section):
    cutoff: float = Field(0.363, gt=0, le=1)  # SFace cosine similarity
    min_photos: PositiveInt = 5
    max_photos: PositiveInt = 10

    @model_validator(mode="after")
    def _minimum_within_maximum(self) -> FaceConfig:
        if self.min_photos > self.max_photos:
            raise ValueError("face.min_photos is above face.max_photos")
        return self


class VoiceEnrolConfig(_Section):
    min_clips: PositiveInt = 10
    max_clips: PositiveInt = 20

    @model_validator(mode="after")
    def _minimum_within_maximum(self) -> VoiceEnrolConfig:
        if self.min_clips > self.max_clips:
            raise ValueError("voice_enrol.min_clips is above voice_enrol.max_clips")
        return self


class BackupConfig(_Section):
    hour: int = Field(3, ge=0, le=23)
    keep: PositiveInt = 14


class StatsConfig(_Section):
    interval_seconds: PositiveInt = 5


class Config(_Section):
    """The shape of `config/jarvis.yaml`. Only `skills` accepts keys core does not know."""

    timezone: str = "Asia/Kolkata"
    session: SessionConfig = SessionConfig()
    pin: PinConfig = PinConfig()
    limits: LimitsConfig = LimitsConfig()
    match: MatchConfig = MatchConfig()
    confirm: ConfirmConfig = ConfirmConfig()
    outbound_timeout_s: PositiveFloat = 10
    personalities: PersonalitiesConfig = PersonalitiesConfig()
    models_dir: str = "/models"
    stt: SttConfig = SttConfig()
    voice_check: VoiceCheckConfig = VoiceCheckConfig()
    face: FaceConfig = FaceConfig()
    voice_enrol: VoiceEnrolConfig = VoiceEnrolConfig()
    backup: BackupConfig = BackupConfig()
    stats: StatsConfig = StatsConfig()
    skills: dict[str, dict[str, Any]] = {}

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


def _origin(raw: str) -> str:
    """`http(s)://host[:port]` as a browser sends it: lowercase, without the default port. Raises otherwise."""
    refusal = ValueError(f"JARVIS_SITE_ORIGIN: not an origin such as https://host:port: {raw!r}")
    text = raw.removesuffix("/")
    if any(mark in text for mark in "@*?#\\ "):
        raise refusal
    parts = urlsplit(text)
    try:
        port = parts.port
    except ValueError as exc:
        raise refusal from exc
    host = parts.hostname
    if parts.scheme not in DEFAULT_PORTS or not host or parts.path or parts.netloc.endswith(":") or port == 0:
        raise refusal
    host = f"[{host}]" if ":" in host else host
    return f"{parts.scheme}://{host}" + ("" if port in (None, DEFAULT_PORTS[parts.scheme]) else f":{port}")


def _origins(raw: str) -> tuple[str, ...]:
    origins = tuple(_origin(part.strip()) for part in raw.split(",") if part.strip())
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
