"""One path from input text to a reply, used by every kind of input (contracts section 6)."""

from __future__ import annotations

import asyncio
import random
import secrets
from collections.abc import Coroutine
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal

from core import history
from core.auth import Session
from core.config import Config
from core.context import Clock, SafeLogger, iso_utc
from core.db import Database
from core.matcher import BadArgs, Match, Matcher, Suggestion
from core.personalities import Personalities, Personality
from core.skills import Skills
from core.skills.api import Reply, SkillError
from core.text import normalize, words

PRIVATE = "(private)"
NOT_UNDERSTOOD = "Sorry, I didn't understand that."
NOTHING_TO_CONFIRM = "There is nothing to confirm."
CANCELLED = "Cancelled. Nothing was done."
TOO_SHORT = "That was too short to check. Tap Yes or No, or say a longer answer."
REJECTED = "Sorry, I only listen to Archit."

Source = Literal["typed", "voice"]


@dataclass(frozen=True)
class PendingConfirm:
    id: str
    expires_at: datetime


@dataclass(frozen=True)
class CommandResult:
    status: str
    reply: str
    personality: str
    action: str | None = None
    heard: str | None = None
    suggestion: str | None = None
    confirm: PendingConfirm | None = None
    fixed: bool = False  # audio may be cached; always False for a private action

    def to_json(self) -> dict[str, Any]:
        confirm = self.confirm and {"id": self.confirm.id, "expires_at": iso_utc(self.confirm.expires_at)}
        return {
            "status": self.status,
            "reply": self.reply,
            "personality": self.personality,
            "action": self.action,
            "heard": self.heard,
            "suggestion": self.suggestion,
            "confirm": confirm,
        }


class ConfirmationNotFound(Exception):
    """No such question for this session: answered, expired, cancelled or someone else's."""


@dataclass(frozen=True)
class _Command:
    skill: str
    action: str
    args: dict[str, Any]
    phrase: str


@dataclass(frozen=True)
class _Pending:
    confirm: PendingConfirm
    command: _Command


@dataclass(frozen=True)
class _Turn:
    session: Session
    source: Source
    heard: str
    personality: Personality


class Pipeline:
    def __init__(
        self,
        *,
        db: Database,
        clock: Clock,
        config: Config,
        skills: Skills,
        matcher: Matcher,
        personalities: Personalities,
        log: SafeLogger,
    ) -> None:
        self._db = db
        self._clock = clock
        self._config = config
        self._skills = skills
        self._matcher = matcher
        self._personalities = personalities
        self._log = log
        self._pending: dict[str, _Pending] = {}  # by session id, in memory only
        self._tasks: set[asyncio.Task[CommandResult]] = set()

    async def run_text(
        self, text: str, *, source: Source, session: Session, clip_seconds: float | None = None
    ) -> CommandResult:
        return await self._own_task(self._run_text(text, source, session, clip_seconds))

    async def answer(self, confirm_id: str, yes: bool, *, session: Session) -> CommandResult:
        """The Yes and No buttons. Raises `ConfirmationNotFound`."""
        return await self._own_task(self._tap(confirm_id, yes, session))

    async def record_rejected(self, session: Session) -> CommandResult:
        """A clip that failed the voice check: nothing of what it said is kept (D-007)."""
        personality = await self._personalities.active()
        await history.add(
            self._db, self._clock, heard=None, action=None, result="rejected", status="rejected", source="voice"
        )
        return CommandResult("rejected", REJECTED, personality.id)

    async def close(self) -> None:
        """Let running commands finish."""
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _own_task(self, work: Coroutine[Any, Any, CommandResult]) -> CommandResult:
        """A dropped connection neither cancels a command nor repeats it."""
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return await asyncio.shield(task)

    async def _run_text(self, text: str, source: Source, session: Session, clip_seconds: float | None) -> CommandResult:
        said = text.strip()
        if source == "voice":
            said = said.removesuffix(".").rstrip()
        named, rest = self._wake(said)
        if named:
            await self._personalities.set_active(named.id)
        turn = _Turn(session, source, said, named or await self._personalities.active())
        if (word := normalize(rest)) in ("yes", "no"):
            return await self._answer(turn, word == "yes", clip_seconds)
        self._pending.pop(session.id, None)  # any other input cancels the question
        if source == "voice" and not named:
            reply = f"Please say a name first, for example {turn.personality.name}."
            return await self._finish(turn, "unknown", Reply(reply))
        if named and not rest:
            return await self._finish(turn, "ok", Reply(random.choice(named.greetings), fixed=True))
        match self._matcher.match(rest, self._clock.now()):
            case Match(skill, action, args, phrase):
                return await self._execute(turn, _Command(skill, action, args, phrase), confirmed=False)
            case BadArgs(skill, action, phrase, message):
                return await self._finish(
                    turn,
                    "error",
                    Reply(message),
                    action=f"{skill}.{action}",
                    template=self._private(skill, action, phrase),
                )
            case Suggestion(phrase):
                owner = self._matcher.owner(phrase)
                return await self._finish(
                    turn,
                    "suggestion",
                    Reply(f"I didn't run anything. Did you mean “{phrase}”?"),
                    suggestion=phrase,
                    template=self._private(*owner, phrase) if owner else None,
                )
            case None:
                return await self._finish(turn, "unknown", Reply(NOT_UNDERSTOOD))

    def _wake(self, said: str) -> tuple[Personality | None, str]:
        """The personality called at the start (the longest name that fits), and the text after its name."""
        parts = words(said)
        found: tuple[int, Personality | None] = (0, None)
        for personality in self._personalities.all():
            for name in (personality.name, *personality.also_heard_as):
                wanted = normalize(name).split()
                if len(wanted) > found[0] and [w.norm for w in parts[: len(wanted)]] == wanted:
                    found = (len(wanted), personality)
        count, named = found
        if not named:
            return None, said
        return named, said[parts[count - 1].end :].lstrip(" \t\r\n,.!?;:-\u2013\u2014")

    def _waiting(self, session: Session) -> _Pending | None:
        pending = self._pending.get(session.id)
        if pending and self._clock.utcnow() >= pending.confirm.expires_at:
            del self._pending[session.id]
            return None
        return pending

    async def _tap(self, confirm_id: str, yes: bool, session: Session) -> CommandResult:
        pending = self._waiting(session)
        if not pending or pending.confirm.id != confirm_id:
            raise ConfirmationNotFound
        turn = _Turn(session, "typed", "yes" if yes else "no", await self._personalities.active())
        return await self._answer(turn, yes, None)

    async def _answer(self, turn: _Turn, yes: bool, clip_seconds: float | None) -> CommandResult:
        pending = self._waiting(turn.session)
        if not pending:
            return await self._finish(turn, "unknown", Reply(NOTHING_TO_CONFIRM))
        command = pending.command
        action = f"{command.skill}.{command.action}"
        template = self._private(command.skill, command.action, command.phrase)
        minimum = self._config.voice_check.confirm_min_seconds
        if yes and turn.source == "voice" and clip_seconds is not None and clip_seconds < minimum:
            return await self._finish(
                turn, "confirm", Reply(TOO_SHORT), action=action, template=template, confirm=pending.confirm
            )
        del self._pending[turn.session.id]  # taken before running, so one yes runs once
        if not yes:
            return await self._finish(turn, "cancelled", Reply(CANCELLED), action=action, template=template)
        return await self._execute(turn, command, confirmed=True)

    async def _execute(self, turn: _Turn, command: _Command, *, confirmed: bool) -> CommandResult:
        skill, name = command.skill, command.action
        declared = self._skills.action(skill, name)
        assert declared is not None  # the matcher and the pending questions hold loaded actions only
        action = f"{skill}.{name}"
        template = self._private(skill, name, command.phrase)
        try:
            if missing := self._skills.missing(skill):
                raise SkillError(missing)
            context = self._skills.context(skill, turn.personality)
            if declared.confirm and not confirmed:
                question = await self._skills.confirm(skill, name, command.args, context)
                expires = self._clock.utcnow() + timedelta(seconds=self._config.confirm.expires_seconds)
                pending = PendingConfirm(secrets.token_urlsafe(16), expires)
                asked = _Command(skill, name, question.args, command.phrase)
                self._pending[turn.session.id] = _Pending(pending, asked)
                reply = Reply(question.question)
                return await self._finish(turn, "confirm", reply, action=action, template=template, confirm=pending)
            reply = await self._skills.run(skill, name, command.args, context)
        except Exception as exc:
            error = self._skills.failure(skill, exc)
            reply = Reply(error.message, error.summary)
            return await self._finish(turn, "error", reply, action=action, template=template)
        return await self._finish(turn, "ok", reply, action=action, template=template)

    def _private(self, skill: str, action: str, phrase: str) -> str | None:
        """The phrase to store instead of what was said, when the action is private."""
        declared = self._skills.action(skill, action)
        return phrase if declared and declared.private else None

    async def _finish(
        self,
        turn: _Turn,
        status: str,
        reply: Reply,
        *,
        action: str | None = None,
        template: str | None = None,
        suggestion: str | None = None,
        confirm: PendingConfirm | None = None,
    ) -> CommandResult:
        """Write history and build the result. `template` is given for private actions only (D-006)."""
        private = template is not None
        await history.add(
            self._db,
            self._clock,
            heard=template if private else turn.heard,
            action=action,
            result=(reply.summary or PRIVATE) if private else reply.text,
            status=status,
            source=turn.source,
        )
        return CommandResult(
            status,
            reply.text,
            turn.personality.id,
            action=action,
            heard=turn.heard,
            suggestion=suggestion,
            confirm=confirm,
            fixed=reply.fixed and not private,
        )
