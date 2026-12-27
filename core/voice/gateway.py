"""One spoken command: decode, check the voice beside transcribing, then run it. And speak a reply.

No audio is written to disk, and nothing said in a rejected clip is kept (contracts sections 8 and 14).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from datetime import datetime

from starlette.datastructures import State

from core import audio, auth
from core.auth import Session
from core.context import SafeLogger
from core.models import Audio, ModelUnavailable, SpeechToText, run
from core.pipeline import CommandResult, Link, Pipeline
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

        heard, accepted = await self._check_and_transcribe(stt, samples)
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

    async def _check_and_transcribe(self, stt: SpeechToText, samples: Audio) -> tuple[str | BaseException, bool]:
        """Both at once. The words (or why there are none), and whether the voice was accepted."""
        hints = [
            name for one in self._state.personalities.all() for name in (one.name, *one.also_heard_as)
        ]  # read on the loop, used on the model's thread
        timings: dict[str, int] = {}
        started = time.monotonic()

        def since_start() -> int:
            return round((time.monotonic() - started) * 1000)

        async def transcribe() -> str | BaseException:
            try:
                return (await run("stt", stt.transcribe, samples, hints)).strip()
            except Exception as exc:  # reported only if the voice is accepted
                return exc
            finally:
                timings["transcribed_ms"] = since_start()

        async def check() -> bool:
            try:
                async with asyncio.timeout(self._state.settings.config.voice_check.timeout_s):
                    return await auth.verify_speaker(samples) is True
            except Exception as exc:  # a check that fails in any way runs nothing
                self._log.exception("voice_check_failed", exc)
                return False
            finally:
                timings["checked_ms"] = since_start()

        heard, accepted = await asyncio.gather(transcribe(), check())
        self._log.info("clip_checked", accepted=accepted, **timings)
        return heard, accepted

    async def _say_again(self) -> CommandResult:
        """`rejected`: no history, the session is not extended and a pending question stays."""
        personality = await self._state.personalities.active()
        return CommandResult("rejected", SAY_AGAIN, personality.id)

    async def speak(self, result: CommandResult, send: SendAudio) -> None:
        """One WAV for each sentence, each sent before the next is made. Raises if synthesis fails."""
        models = self._state.models
        personality = self._state.personalities.get(result.personality)
        if not models or not personality:
            return
        engine = models.synth.get(personality.voice_engine)
        if engine is None:  # not installed: the text stands
            return
        try:
            for seq, sentence in enumerate(sentences(result.reply)):
                wav = await run(
                    personality.voice_engine, engine.synthesize, sentence, personality.voice, personality.pitch
                )
                await send(seq, False, wav)
        except ModelUnavailable as exc:
            self._log.exception("speech_unavailable", exc)
