"""One path from input text to a reply, used by every kind of input (contracts section 6)."""

from __future__ import annotations

import asyncio
import random
import secrets
import sqlite3
from collections.abc import Coroutine
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal, TypeVar

from core import history
from core.auth import Session
from core.config import Config
from core.context import Clock, SafeLogger, iso_utc
from core.db import Database
from core.matcher import BadArgs, Match, Matcher, Suggestion
from core.matcher.daytime import PASSED, passed
from core.personalities import Personalities, Personality
from core.skills import Skills
from core.skills.api import PRIVATE, Reply, SkillError
from core.text import encodable, normalize, words

NOT_UNDERSTOOD = "Sorry, I didn't understand that."
NOTHING_TO_CONFIRM = "There is nothing to confirm."
CANCELLED = "Cancelled. Nothing was done."
TOO_SHORT = "That was too short to check. Tap Yes or No, or say a longer answer."
NOT_ASKED_YET = "I hadn't asked yet when you said that. Please answer again."
REJECTED = "Sorry, I only listen to Archit."
NOT_HERE = "That question was not asked here, so nothing was run. Please ask again."

Source = Literal["typed", "voice"]
_Result = TypeVar("_Result")


@dataclass(frozen=True)
class PendingConfirm:
    id: str
    expires_at: datetime


@dataclass(eq=False)
class Link:
    """One live connection. A question belongs to the one it was asked on, and ends with it (D-064)."""

    closed: bool = False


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
    touches: bool = True  # False: not proof that the user is there, so the session is not extended (not sent)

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
    asked_at: datetime
    matched: dict[str, Any]  # the arguments as matched; the question may have replaced those in `command`
    link: Link | None  # None: asked over plain HTTP, so only its id answers it


@dataclass(frozen=True)
class _Turn:
    session: Session
    source: Source
    heard: str
    personality: Personality
    number: int  # counts the session's inputs, so a slow command knows a newer one arrived
    link: Link | None = None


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
        self._inputs: dict[str, int] = {}  # by session id
        self._tasks: set[asyncio.Task[Any]] = set()

    async def run_text(
        self,
        text: str,
        *,
        source: Source,
        session: Session,
        speech_seconds: float | None = None,
        recorded_at: datetime | None = None,
        link: Link | None = None,
    ) -> CommandResult:
        """`speech_seconds`: detected speech without silence. `recorded_at`: when recording began.

        `link`: the connection the input came on. A bare yes or no answers only a question asked on the same one.
        """
        return await self._own_task(self._run_text(text, source, session, speech_seconds, recorded_at, link))

    async def short_reply(
        self, speech_seconds: float, *, session: Session, link: Link | None = None
    ) -> CommandResult | None:
        """The tap-or-say-more reply while a question is pending and the speech is too short, else None.

        Given whatever the voice check says, so it keeps no words and does not extend the session.
        """
        pending = self._waiting(session)
        if not pending or not self._asked_on(pending, link):
            return None
        if speech_seconds >= self._config.voice_check.confirm_min_seconds:
            return None
        command = pending.command
        personality = await self._personalities.active()
        action = f"{command.skill}.{command.action}"
        private = self._private(command.skill, command.action, command.phrase)
        await history.add(
            self._db,
            self._clock,
            heard=private,
            action=action,
            result=PRIVATE if private else TOO_SHORT,
            status="confirm",
            source="voice",
        )
        return CommandResult(
            "confirm", TOO_SHORT, personality.id, action=action, confirm=pending.confirm, touches=False
        )

    async def answer(self, confirm_id: str, yes: bool, *, session: Session) -> CommandResult:
        """The Yes and No buttons. Raises `ConfirmationNotFound`."""
        return await self._own_task(self._tap(confirm_id, yes, session))

    async def refuse(self, session: Session) -> None:
        """A typed text or a tap the server would not take: the person has moved on all the same (TF-04, BL-45).

        It takes its place in line like any input, so it is applied after the inputs given before it.
        """
        await self._own_task(self._refuse(session))

    async def disconnected(self, link: Link) -> None:
        """The connection is gone: what was asked on it can no longer be answered, by id or by word.

        It takes its place in line like any input, so a yes that arrived before the loss still counts.
        """
        await self._own_task(self._disconnected(link))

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

    async def _own_task(self, work: Coroutine[Any, Any, _Result]) -> _Result:
        """A dropped connection neither cancels a command nor repeats it."""
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return await asyncio.shield(task)

    def _new_input(self, session: Session) -> int:
        number = self._inputs[session.id] = self._inputs.get(session.id, 0) + 1
        return number

    async def _refuse(self, session: Session) -> None:
        self._new_input(session)  # voids a question that a slower command has yet to ask
        self._pending.pop(session.id, None)

    async def _disconnected(self, link: Link) -> None:
        link.closed = True  # a question still being made on it is not asked
        for session_id in [key for key, pending in self._pending.items() if pending.link is link]:
            del self._pending[session_id]

    async def _run_text(
        self,
        text: str,
        source: Source,
        session: Session,
        speech_seconds: float | None,
        recorded_at: datetime | None,
        link: Link | None,
    ) -> CommandResult:
        said = text.strip()
        if source == "voice":
            said = said.removesuffix(".").rstrip()
        named, rest = self._wake(said)
        word = normalize(rest)
        # The pending question is dealt with before anything is awaited, so inputs take effect in the order given.
        number = self._new_input(session)
        pending, refusal, elsewhere = None, None, False
        if word in ("yes", "no"):
            pending = self._waiting(session)
            if pending and not self._asked_on(pending, link):
                pending, elsewhere = None, True  # it goes like any other input, so no later yes can be mistaken
            if pending and word == "yes" and source == "voice":
                refusal = self._spoken_yes_refusal(pending, speech_seconds, recorded_at)
            if not refusal:
                self._pending.pop(session.id, None)  # taken before running, so one yes runs once
        else:
            self._pending.pop(session.id, None)  # any other input cancels the question

        if named:
            try:
                await self._personalities.set_active(named.id)
            except sqlite3.Error as exc:  # the command still runs, answered by the one that was named (BL-41)
                self._log.exception("personality_not_saved", exc, personality=named.id)
        turn = _Turn(session, source, said, named or await self._personalities.active(), number, link)
        if elsewhere:
            return await self._finish(turn, "unknown", Reply(NOT_HERE))
        if word in ("yes", "no"):
            return await self._answer(turn, pending, word == "yes", refusal)
        if source == "voice" and not named:
            reply = f"Please say a name first, for example {turn.personality.name}."
            return await self._finish(turn, "unknown", Reply(reply), unheard=self._starts_private(rest))
        if named and not rest:
            return await self._finish(turn, "ok", Reply(random.choice(named.greetings), fixed=True))
        # Off the event loop: a long sentence can take a while to lay the phrases over.
        match await asyncio.to_thread(self._matcher.match, rest, self._clock.now(), spoken=turn.source == "voice"):
            case Match(skill, action, args, phrase):
                return await self._execute(turn, _Command(skill, action, args, phrase), confirmed=False)
            case BadArgs(skill, action, phrase, message):
                template = self._private(skill, action, phrase)
                return await self._finish(turn, "error", Reply(message), action=f"{skill}.{action}", template=template)
            case Suggestion(phrase):
                owner = self._matcher.owner(phrase)
                return await self._finish(
                    turn,
                    "suggestion",
                    Reply(f"I didn't run anything. Did you mean “{phrase}”?"),
                    suggestion=phrase,
                    template=self._private(*owner, phrase) if owner else None,
                    unheard=self._starts_private(rest),
                )
            case None:
                return await self._finish(turn, "unknown", Reply(NOT_UNDERSTOOD), unheard=self._starts_private(rest))

    def _starts_private(self, said: str) -> bool:
        """Unclear input that may be a private command: its words are not stored."""
        first = words(said)[:1]
        return bool(first) and first[0].norm in self._matcher.private_first_words

    def _spoken_yes_refusal(
        self, pending: _Pending, speech_seconds: float | None, recorded_at: datetime | None
    ) -> str | None:
        """Why a spoken yes does not count. What cannot be checked does not count either."""
        if recorded_at is None or pending.asked_at >= recorded_at:
            return NOT_ASKED_YET
        if speech_seconds is None or speech_seconds < self._config.voice_check.confirm_min_seconds:
            return TOO_SHORT
        return None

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

    @staticmethod
    def _asked_on(pending: _Pending, link: Link | None) -> bool:
        return link is not None and pending.link is link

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
        del self._pending[session.id]  # nothing awaited since the check, so one question is answered once
        number = self._new_input(session)
        turn = _Turn(session, "typed", "yes" if yes else "no", await self._personalities.active(), number)
        return await self._answer(turn, pending, yes, None)

    async def _answer(self, turn: _Turn, pending: _Pending | None, yes: bool, refusal: str | None) -> CommandResult:
        if not pending:
            return await self._finish(turn, "unknown", Reply(NOTHING_TO_CONFIRM))
        command = pending.command
        action = f"{command.skill}.{command.action}"
        template = self._private(command.skill, command.action, command.phrase)
        if refusal:  # the question stays
            return await self._finish(
                turn, "confirm", Reply(refusal), action=action, template=template, confirm=pending.confirm
            )
        if not yes:
            return await self._finish(turn, "cancelled", Reply(CANCELLED), action=action, template=template)
        if passed(pending.matched, self._clock.now()):  # it was ahead when asked (D-015)
            return await self._finish(turn, "error", Reply(PASSED), action=action, template=template)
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
                # A newer input, or the loss of its connection, voided it before it was asked.
                if self._inputs[turn.session.id] != turn.number or (turn.link and turn.link.closed):
                    return await self._finish(turn, "cancelled", Reply(CANCELLED), action=action, template=template)
                expires = self._clock.utcnow() + timedelta(seconds=self._config.confirm.expires_seconds)
                pending = PendingConfirm(secrets.token_urlsafe(16), expires)
                asked = _Command(skill, name, question.args, command.phrase)
                self._pending[turn.session.id] = _Pending(pending, asked, self._clock.utcnow(), command.args, turn.link)
                reply = Reply(encodable(question.question))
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
        unheard: bool = False,
    ) -> CommandResult:
        """Write history and build the result. `template` is given for private actions only (D-006).

        `unheard`: keep no words of the input.
        """
        private = template is not None
        text = encodable(reply.text)  # a skill's text may come from an outside service
        await history.add(
            self._db,
            self._clock,
            heard=template if private else None if unheard else turn.heard,
            action=action,
            result=(reply.summary or PRIVATE) if private else text,
            status=status,
            source=turn.source,
        )
        return CommandResult(
            status,
            text,
            turn.personality.id,
            action=action,
            heard=encodable(turn.heard),
            suggestion=suggestion,
            confirm=confirm,
            fixed=reply.fixed and not private,
        )
