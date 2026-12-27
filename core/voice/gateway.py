"""One spoken command: decode, check the voice beside transcribing, then run it. And speak a reply.

No command audio is written to disk, and nothing said in a rejected clip is kept (contracts sections 8 and 14).
Only the spoken audio of set lines is kept (contracts section 10).
"""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from datetime import datetime

from starlette.datastructures import State

from core import audio, auth
from core.auth import Session
from core.context import SafeLogger
from core.models import Audio, ModelUnavailable, SpeechToText, Synthesiser, run
from core.personalities import Personality
from core.pipeline import SET_LINES, CommandResult, Link, Pipeline, name_first
from core.voice.cache import AudioCache
from core.voice.sentences import sentences

SendAudio = Callable[[int, bool, bytes], Awaitable[None]]  # seq, filler, wav

SAY_AGAIN = "I didn't catch that. Please say it again."
NOT_SET_UP = "Voice is not set up yet."
UNREADABLE = "That clip could not be read."
TOO_LONG = "That recording is too long."


class ClipError(Exception):
    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message)
        self.code = code  # "bad_request" | "too_large"
        self.message = message


def _read(data: bytes, mime: str, max_seconds: float) -> tuple[Audio, float]:
    """The samples and how much of them is speech. Blocks."""
    samples = audio.decode(data, mime, max_seconds)
    return samples, audio.speech_seconds(samples)


class VoiceGateway:
    def __init__(self, state: State) -> None:
        self._state = state
        self._log = SafeLogger()
        self._cache = AudioCache(state.settings.data_dir / "audio")
        self._live = 0  # clips and replies being worked on; nothing is made ahead meanwhile
        self._idle = asyncio.Event()
        self._idle.set()

    @contextmanager
    def _busy(self) -> Iterator[None]:
        self._live += 1
        self._idle.clear()
        try:
            yield
        finally:
            self._live -= 1
            if not self._live:
                self._idle.set()

    async def clip(
        self,
        data: bytes,
        mime: str,
        session: Session,
        recorded_at: datetime,
        *,
        link: Link | None = None,
        order: int | None = None,
        shown: str | None = None,
    ) -> CommandResult:
        """Raises `ClipError` for a clip that cannot be used at all. `link`: the connection it came on.

        `order`, `shown`: as for `Pipeline.run_text`, both taken when the clip was given.
        """
        pipeline: Pipeline = self._state.pipeline
        order = pipeline.stamp(session) if order is None else order
        models = self._state.models
        stt: SpeechToText | None = models.stt if models else None
        if stt is None:
            raise ClipError("bad_request", NOT_SET_UP)
        if not data:
            return await self._say_again()
        limit = self._state.settings.config.limits.clip_seconds + 1  # the page stops at clip_seconds
        try:
            samples, seconds = await asyncio.to_thread(_read, data, mime, limit)
        except audio.TooLong as exc:
            raise ClipError("too_large", TOO_LONG) from exc
        except audio.AudioError as exc:
            raise ClipError("bad_request", UNREADABLE) from exc
        if not seconds:
            return await self._say_again()

        with self._busy():
            heard, accepted = await self._check_and_transcribe(stt, samples, seconds)
        if not accepted:
            short = await pipeline.short_reply(seconds, session=session, link=link, order=order, shown=shown)
            return short or await pipeline.record_rejected(session)
        if isinstance(heard, ModelUnavailable):
            raise ClipError("bad_request", NOT_SET_UP) from heard
        if isinstance(heard, BaseException):
            raise heard
        if not heard:
            return await self._say_again()
        return await pipeline.run_text(
            heard,
            source="voice",
            session=session,
            speech_seconds=seconds,
            recorded_at=recorded_at,
            link=link,
            order=order,
            shown=shown,
        )

    async def _check_and_transcribe(
        self, stt: SpeechToText, samples: Audio, seconds: float
    ) -> tuple[str | BaseException, bool]:
        """Both at once. The words (or why there are none), and whether the voice was accepted."""
        hints = [
            name for one in self._state.personalities.all() for name in (one.name, *one.also_heard_as)
        ]  # read on the loop, used on the model's thread
        commands = self._state.matcher.spoken_words()
        things = await self._state.skills.hint_words()
        timings: dict[str, int] = {}
        scores: dict[str, float] = {}  # the voice check's, when it got that far
        started = time.monotonic()

        def since_start() -> int:
            return round((time.monotonic() - started) * 1000)

        async def transcribe() -> str | BaseException:
            try:
                return (await run("stt", stt.transcribe, samples, hints, commands, things)).strip()
            except Exception as exc:  # reported only if the voice is accepted
                return exc
            finally:
                timings["transcribed_ms"] = since_start()

        async def check() -> bool:
            try:
                async with asyncio.timeout(self._state.settings.config.voice_check.timeout_s):
                    accepted = await auth.verify_speaker(samples) is True
                    if (score := auth.last_score.get()) is not None:
                        scores["score"] = round(score, 2)
                    return accepted
            except Exception as exc:  # a check that fails in any way runs nothing
                self._log.exception("voice_check_failed", exc)
                return False
            finally:
                timings["checked_ms"] = since_start()

        heard, accepted = await asyncio.gather(transcribe(), check())
        self._log.info("clip_checked", accepted=accepted, speech_s=round(seconds, 2), **scores, **timings)
        return heard, accepted

    async def _say_again(self) -> CommandResult:
        """`rejected`: no history, the session is not extended and a pending question stays."""
        personality = await self._state.personalities.active()
        return CommandResult("rejected", SAY_AGAIN, personality.id, fixed=True)

    async def speak(self, result: CommandResult, send: SendAudio) -> None:
        """One WAV for each sentence, each sent before the next is made. Raises if synthesis fails.

        A live Kokoro answer is slow to start, so "Let me check." goes first (R-097).
        """
        models = self._state.models
        personality = self._state.personalities.get(result.personality)
        if not models or not personality:
            return
        engine = models.synth.get(personality.voice_engine)
        if engine is None:  # not installed: the text stands
            return
        pieces = sentences(result.reply)
        with self._busy():
            try:
                seq = 0
                live = pieces and not result.fixed and personality.voice_engine == "kokoro"
                if live and not await asyncio.to_thread(self._cache.has, *self._key(personality, pieces[0])):
                    for sentence in sentences(random.choice(personality.filler)):
                        await send(seq, True, await self._wav(engine, personality, sentence, keep=True))
                        seq += 1
                for sentence in pieces:
                    await send(seq, False, await self._wav(engine, personality, sentence, keep=result.fixed))
                    seq += 1
            except ModelUnavailable as exc:
                self._log.exception("speech_unavailable", exc)

    @staticmethod
    def _key(personality: Personality, sentence: str) -> tuple[str, str, float, str]:
        return personality.voice_engine, personality.voice, personality.pitch, sentence

    async def _wav(self, engine: Synthesiser, personality: Personality, sentence: str, *, keep: bool) -> bytes:
        """The kept audio of a sentence, else made now. `keep`: it is a set line."""
        key = self._key(personality, sentence)
        wav = await asyncio.to_thread(self._cache.read, *key)
        if wav is None:
            wav = await run(personality.voice_engine, engine.synthesize, sentence, personality.voice, personality.pitch)
            if keep:
                await asyncio.to_thread(self._cache.write, *key, wav)
        return wav

    async def warm(self) -> None:
        """Make the audio of every set line ahead, the active personality's first (R-096).

        One sentence at a time and only while no command is in hand, so a live one waits for one sentence at most.
        """
        models = self._state.models
        if not models:
            return
        active = await self._state.personalities.active()
        for personality in sorted(self._state.personalities.all(), key=lambda one: one.id != active.id):
            engine = models.synth.get(personality.voice_engine)
            if engine is None:
                continue
            try:
                if load := getattr(engine, "load", None):  # Kokoro: now, not at the first command
                    await run(personality.voice_engine, load)
                lines = [
                    *personality.filler,
                    *personality.greetings,
                    *(line for replies in personality.replies.values() for line in replies),
                    *SET_LINES,
                    SAY_AGAIN,
                    name_first(personality.name),
                    *await self._state.skills.fixed_lines(personality),
                ]
                for sentence in dict.fromkeys(piece for line in lines for piece in sentences(line)):
                    await self._idle.wait()
                    if not await asyncio.to_thread(self._cache.has, *self._key(personality, sentence)):
                        await self._wav(engine, personality, sentence, keep=True)
            except Exception as exc:  # they are then made when first said
                self._log.exception("audio_not_made_ahead", exc, personality=personality.id)
        self._log.info("set_lines_ready")
