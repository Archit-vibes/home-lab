"""The registry of loaded skills, and running their actions (contracts sections 4 and 5)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from core.config import Settings
from core.context import Clock, Context, HttpClient, SafeLogger
from core.db import Database
from core.personalities import Personalities, Personality
from core.skills.api import Confirmation, Reply, SkillError
from core.skills.loader import Skill
from core.skills.manifest import Action


@dataclass(frozen=True)
class ActionInfo:
    skill: str
    action: str
    params: tuple[str, ...]
    private: bool
    available: bool
    reason: str | None


class Skills:
    def __init__(
        self,
        loaded: Sequence[Skill],
        *,
        db: Database,
        settings: Settings,
        clock: Clock,
        http: HttpClient,
        log: SafeLogger,
        personalities: Personalities,
    ) -> None:
        self._skills = {skill.name: skill for skill in loaded}
        self._db = db
        self._settings = settings
        self._clock = clock
        self._http = http
        self._log = log
        self._personalities = personalities
        self._refused = {skill.name: reason for skill in loaded if (reason := self._check_config(skill))}

    def _check_config(self, skill: Skill) -> str | None:
        """Why the skill's settings are refused, asked once at start."""
        if skill.check_config is None:
            return None
        try:
            reason = skill.check_config(self._settings.config.skills.get(skill.name, {}))
        except (Exception, SystemExit) as exc:  # a skill cannot stop the app (BL-42)
            self._log.exception("skill_config_bad", exc, skill=skill.name)
            return f"{skill.name} is not set up: its settings could not be checked."
        if reason is None:
            return None
        self._log.error("skill_config_bad", skill=skill.name)
        return f"{skill.name} is not set up: {reason}"

    def all(self) -> list[Skill]:
        return list(self._skills.values())

    def context(self, name: str, personality: Personality) -> Context:
        return Context(
            db=self._db,
            config=self._settings.config.skills.get(name, {}),
            settings=self._settings,
            clock=self._clock,
            http=self._http,
            log=self._log,
            personality=personality,
        )

    def missing(self, name: str) -> str | None:
        """The message for a skill whose `requires` entries are not all there, or whose settings are refused."""
        if name in self._refused:
            return self._refused[name]
        requires = self._skills[name].manifest.requires
        section = self._settings.config.skills.get(name, {})
        names = [env for env in requires.env if self._settings.secret(env) is None]
        names += [key for key in requires.config if section.get(key) in (None, "")]
        return f"{name} is not set up yet: {', '.join(names)} missing." if names else None

    def action(self, skill: str, action: str) -> Action | None:
        loaded = self._skills.get(skill)
        return loaded.manifest.actions.get(action) if loaded else None

    def params(self, skill: str, action: str) -> tuple[str, ...] | None:
        """None when the skill or action is not loaded."""
        found = self.action(skill, action)
        return None if found is None else tuple(found.params)

    def actions(self) -> list[ActionInfo]:
        found = []
        for name, skill in self._skills.items():
            reason = self.missing(name)
            for action_name, action in skill.manifest.actions.items():
                info = ActionInfo(name, action_name, tuple(action.params), action.private, reason is None, reason)
                found.append(info)
        return found

    async def confirm(self, skill: str, action: str, args: dict[str, Any], ctx: Context) -> Confirmation:
        """The question to ask before running, and the arguments to run with."""
        function = self._skills[skill].functions.get(f"confirm_{action}")
        answer = await function(ctx, **args) if function else "Are you sure?"
        return answer if isinstance(answer, Confirmation) else Confirmation(str(answer), args)

    async def run(self, skill: str, action: str, args: dict[str, Any], ctx: Context) -> Reply:
        """Run an action or an event. An event may return None, given here as empty text."""
        result = await self._skills[skill].functions[action](ctx, **args)
        if isinstance(result, Reply):
            return result
        if result is None or isinstance(result, str):
            return Reply(result or "")
        raise TypeError("a handler returns text or a Reply")

    def failure(self, skill: str, exc: Exception) -> SkillError:
        """A handler's error in plain words. Anything but `SkillError` is logged and named by skill only."""
        if isinstance(exc, SkillError):
            return exc
        self._log.exception("skill_failed", exc, skill=skill)
        return SkillError(f"Something went wrong with the {skill} skill.")

    async def fixed_lines(self, personality: Personality | None = None) -> list[str]:
        """Every skill's set lines, as said by `personality` (the active one when not given)."""
        lines: list[str] = []
        for name, skill in self._skills.items():
            function = skill.functions.get("fixed_lines")
            if function is None or self.missing(name):
                continue
            try:
                speaker = personality or await self._personalities.active()
                lines.extend(await function(self.context(name, speaker)))
            except Exception as exc:
                self._log.exception("fixed_lines_failed", exc, skill=name)
        return lines

    async def hint_words(self) -> list[str]:
        """Names a skill expects to hear, such as its devices', for the speech hint."""
        words: list[str] = []
        for name, skill in self._skills.items():
            function = skill.functions.get("hint_words")
            if function is None or self.missing(name):
                continue
            try:
                words.extend(await function(self.context(name, await self._personalities.active())))
            except Exception as exc:  # the clip is heard without them
                self._log.exception("hint_words_failed", exc, skill=name)
        return words
