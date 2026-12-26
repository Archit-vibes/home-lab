"""Read `personalities/<id>/` and refuse names that are too alike (contracts section 10, D-044)."""

from __future__ import annotations

from collections.abc import Set
from pathlib import Path
from typing import Literal

import jellyfish
import yaml
from pydantic import BaseModel, ConfigDict, Field
from rapidfuzz import fuzz

from core.context import SafeLogger
from core.personalities import Personality
from core.text import normalize

MAX_AVATAR_BYTES = 200 * 1024


class BrokenPersonality(Exception):
    pass


class _File(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str
    also_heard_as: list[str] = []
    avatar: str
    theme: str
    voice_engine: Literal["piper", "kokoro"]
    voice: str
    pitch: float = 1.0
    greetings: list[str] = Field(min_length=1)
    filler: list[str] = Field(min_length=1)
    replies: dict[str, list[str]]


def _inside(folder: Path, name: str) -> Path:
    path = (folder / name).resolve()
    if not path.is_relative_to(folder.resolve()) or not path.is_file():
        raise BrokenPersonality("a named file is not in the folder")
    return path


def _line(folder: Path, line: str) -> str:
    if not line.startswith("file:"):
        return line
    return _inside(folder, line.removeprefix("file:").strip()).read_text(encoding="utf-8").strip()


def _read(folder: Path) -> tuple[Personality, Path]:
    data = _File.model_validate(yaml.safe_load((folder / "personality.yaml").read_text(encoding="utf-8")))
    if not all(normalize(name) for name in (data.name, *data.also_heard_as)):
        raise BrokenPersonality("an empty name")
    avatar = _inside(folder, data.avatar)
    if avatar.stat().st_size >= MAX_AVATAR_BYTES:
        raise BrokenPersonality("the avatar is too large")
    personality = Personality(
        id=folder.name,
        name=data.name,
        also_heard_as=tuple(data.also_heard_as),
        theme=data.theme,
        voice_engine=data.voice_engine,
        voice=data.voice,
        pitch=data.pitch,
        greetings=tuple(data.greetings),
        filler=tuple(data.filler),
        replies={key: tuple(_line(folder, line) for line in lines) for key, lines in data.replies.items()},
    )
    return personality, avatar


def _sound(name: str) -> str:
    return str(jellyfish.metaphone("".join(c for c in name if c.isalpha())))


def too_alike(first: str, second: str, name_similarity: int) -> bool:
    """True when two names are spelled too much alike, or sound the same."""
    a, b = normalize(first), normalize(second)
    if fuzz.ratio(a, b) >= name_similarity:
        return True
    return bool(_sound(a)) and _sound(a) == _sound(b)


def _names(personality: Personality) -> tuple[str, ...]:
    return (personality.name, *personality.also_heard_as)


def _read_all(directory: Path, known: Set[str], log: SafeLogger | None) -> list[tuple[Personality, Path]]:
    """Every readable folder: those already known first, then folder order."""
    folders = sorted(
        (path for path in directory.glob("*") if path.is_dir() and not path.name.startswith((".", "_"))),
        key=lambda path: (path.name not in known, path.name),
    )
    found: list[tuple[Personality, Path]] = []
    for folder in folders:
        try:
            found.append(_read(folder))
        except Exception as exc:
            if log:
                log.exception("personality_skipped", exc, folder=folder.name)
    return found


def _held(found: list[tuple[Personality, Path]], known: Set[str], default: str) -> set[str]:
    """The ids no command word can remove: the known ones and the default, or else the first."""
    held = {personality.id for personality, _ in found if personality.id in known or personality.id == default}
    return held or {personality.id for personality, _ in found[:1]}


def load(
    directory: Path,
    known: Set[str],
    name_similarity: int,
    first_words: Set[str],
    log: SafeLogger,
    default: str,
) -> list[tuple[Personality, Path]]:
    """Each accepted personality with its avatar file. Those already known win, then folder order."""
    return _accept(_read_all(directory, known, log), known, name_similarity, first_words, log, default)


def installed_names(
    directory: Path, known: Set[str], name_similarity: int, first_words: Set[str], default: str
) -> dict[str, str]:
    """Each name and mishearing of the personalities `load` will accept, normalised, to its id.

    No skill's phrase may start with one (D-059). Logs nothing: `load` does.
    """
    found = _read_all(directory, known, None)
    accepted = _accept(found, known, name_similarity, first_words, None, default)
    return {normalize(name): personality.id for personality, _ in accepted for name in _names(personality)}


def _accept(
    found: list[tuple[Personality, Path]],
    known: Set[str],
    name_similarity: int,
    first_words: Set[str],
    log: SafeLogger | None,
    default: str,
) -> list[tuple[Personality, Path]]:
    """Those of `found` whose names are neither a command word nor too alike."""
    held = _held(found, known, default)
    accepted: list[tuple[Personality, Path]] = []
    for personality, avatar in found:
        names = _names(personality)
        reserved = {"yes", "no"} if personality.id in held else first_words | {"yes", "no"}
        if any(normalize(name) in reserved for name in names):
            if log:
                log.error("personality_name_is_a_command_word", folder=personality.id)
            continue
        clash = next(
            (
                other
                for other, _ in accepted
                if any(too_alike(a, b, name_similarity) for a in names for b in _names(other))
            ),
            None,
        )
        if clash:
            if log:
                log.error("personality_name_too_alike", folder=personality.id, personality=clash.id)
            continue
        accepted.append((personality, avatar))
    return accepted
