"""Load every folder in `skills/`; a broken one is skipped and logged by folder name (contracts section 4)."""

from __future__ import annotations

import importlib
import inspect
import re
import sqlite3
import sys
from collections.abc import Callable, Coroutine, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType
from typing import Any

import yaml
from fastapi import APIRouter

from core.context import SafeLogger
from core.db.migrate import migrate
from core.matcher import phrases
from core.skills.manifest import Manifest

PACKAGE = "jarvis_skills"
RESERVED_NAME = "core"  # core's own migrations are recorded under it
_ACTION_NAME = re.compile(r"[a-z][a-z0-9_]*")
Handler = Callable[..., Coroutine[Any, Any, Any]]


class BrokenSkill(Exception):
    pass


@dataclass
class Skill:
    manifest: Manifest
    functions: dict[str, Handler] = field(default_factory=dict)
    router: APIRouter | None = None
    check_config: Callable[..., Any] | None = None  # why this skill's settings are refused, or None

    @property
    def name(self) -> str:
        return self.manifest.name


def _reset_package(skills_dir: Path) -> None:
    """Make `jarvis_skills.<name>` import from `skills_dir`, forgetting an earlier folder's modules."""
    for name in [name for name in sys.modules if name == PACKAGE or name.startswith(f"{PACKAGE}.")]:
        del sys.modules[name]
    package = ModuleType(PACKAGE)
    package.__path__ = [str(skills_dir)]
    sys.modules[PACKAGE] = package
    importlib.invalidate_caches()


def _function(module: ModuleType, name: str) -> Handler:
    function = getattr(module, name, None)
    if not inspect.iscoroutinefunction(function):
        raise BrokenSkill(f"handler.py has no async function {name}")
    return function


def _has_hooks(router: APIRouter) -> bool:
    """True for startup or shutdown code. It would run with the app's own start and could stop it."""
    plain = type(APIRouter().lifespan_context)
    return bool(router.on_startup or router.on_shutdown) or not isinstance(router.lifespan_context, plain)


def _load(folder: Path, phrase_chars: int) -> Skill:
    if folder.name == RESERVED_NAME:
        raise BrokenSkill("the name is reserved")
    manifest = Manifest.model_validate(yaml.safe_load((folder / "skill.yaml").read_text(encoding="utf-8")))
    if manifest.name != folder.name:
        raise BrokenSkill("the name is not the folder name")
    for action_name, action in manifest.actions.items():
        if not _ACTION_NAME.fullmatch(action_name):
            raise BrokenSkill("bad action name")
        for phrase in action.phrases:
            if reason := phrases.validate(phrase, action.params, phrase_chars):
                raise BrokenSkill(reason)
    skill = Skill(manifest)
    handler = importlib.import_module(f"{PACKAGE}.{manifest.name}.handler")
    for name in [*manifest.actions, *(event.name for event in manifest.events)]:
        skill.functions[name] = _function(handler, name)
    optional = [f"confirm_{name}" for name, action in manifest.actions.items() if action.confirm]
    for name in [*optional, "fixed_lines", "hint_words", "notices", "noticed"]:
        if hasattr(handler, name):
            skill.functions[name] = _function(handler, name)
    if hasattr(handler, "check_config"):
        check = handler.check_config
        if not inspect.isfunction(check) or inspect.iscoroutinefunction(check):
            raise BrokenSkill("check_config is not a plain function")
        skill.check_config = check
    if (folder / "routes.py").is_file():
        router = getattr(importlib.import_module(f"{PACKAGE}.{manifest.name}.routes"), "router", None)
        if router is not None and not isinstance(router, APIRouter):
            raise BrokenSkill("routes.router is not an APIRouter")
        if router is not None and _has_hooks(router):
            raise BrokenSkill("routes.router has a startup or shutdown hook, a lifespan or an included router")
        skill.router = router
    return skill


def _parsed(skill: Skill) -> list[phrases.Phrase]:
    return [phrases.parse(p) for action in skill.manifest.actions.values() for p in action.phrases]


def _called(parsed: list[phrases.Phrase], names: Mapping[str, str]) -> str | None:
    """The id of the personality whose name or mishearing starts one of the phrases."""
    for name, personality in names.items():
        wanted = tuple(name.split())
        if any(phrase.fixed[0][: len(wanted)] == wanted for phrase in parsed):
            return personality
    return None


def load_skills(
    skills_dir: Path, database: sqlite3.Connection, log: SafeLogger, phrase_chars: int, names: Mapping[str, str]
) -> tuple[list[Skill], bool]:
    """Import and migrate every skill folder. A later skill with a taken phrase is skipped.

    A phrase is taken when its fixed words and the places of its placeholders are, whatever they are called.
    A skill with a phrase that starts with one of `names` (normalised personality names, each with its id) is
    skipped too.

    Skills that already have commands come first, so a new folder cannot take an installed skill's phrase.
    Also says whether every migration went through: a skill skipped for that makes health fail (R-197).
    """
    _reset_package(skills_dir)
    loaded: list[Skill] = []
    taken: set[tuple[tuple[str, ...], ...]] = set()
    migrated = True
    known = {name for (name,) in database.execute("SELECT DISTINCT skill FROM commands")}
    folders = sorted(
        (path for path in skills_dir.glob("*") if path.is_dir() and not path.name.startswith((".", "_"))),
        key=lambda path: (path.name not in known, path.name),
    )
    for folder in folders:
        try:
            skill = _load(folder, phrase_chars)
            parsed = _parsed(skill)
            shapes = [phrase.fixed for phrase in parsed]
            if len(set(shapes)) != len(shapes) or taken.intersection(shapes):
                raise BrokenSkill("a built-in phrase is used twice")
            if personality := _called(parsed, names):
                reason = "phrase_starts_with_personality_name"
                log.error("skill_skipped", folder=folder.name, personality=personality, code=reason)
                continue
            try:
                migrate(database, skill.name, folder / "migrations")
            except Exception:
                migrated = False
                raise
        except (Exception, SystemExit) as exc:  # whatever a skill does at import must not stop the app
            log.exception("skill_skipped", exc, folder=folder.name)
            continue
        taken.update(shapes)
        loaded.append(skill)
    return loaded, migrated
