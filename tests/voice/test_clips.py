"""Spoken commands through the WebSocket, with real webm and mp4 clips and fake models."""

import asyncio
import shutil
import tempfile
import time
from pathlib import Path

import pytest

from core import auth
from core.config import ROOT, Config, LimitsConfig, VoiceCheckConfig
from core.models import ModelUnavailable
from core.pipeline import NOT_ASKED_YET, NOT_HERE, REJECTED, TOO_SHORT
from core.voice.gateway import NOT_SET_UP, SAY_AGAIN, TOO_LONG, UNREADABLE
from tests.fakes.app import history, query, running
from tests.fakes.demo_skill import calls
from tests.fakes.speech import MIMES, FakeStt, models, recording, speech_in

from .conftest import App, Check
from .socket import answer, audio, connect, end, speak, start, typed


def notes(app: App) -> list[str]:
    return [row["text"] for row in query(app.client, "SELECT text FROM notes")]


@pytest.mark.parametrize("mime", MIMES)
def test_a_clip_runs_its_command_and_is_spoken(app: App, mime: str) -> None:
    app.stt.texts = ["Jarvis, note Buy 2 litres of milk."]
    with connect(app.client) as socket:
        result = speak(socket, "c1", recording(mime), mime)
        frames, ok = audio(socket, "c1")
    assert (result["status"], result["action"]) == ("ok", "notes.add")
    assert result["heard"] == "Jarvis, note Buy 2 litres of milk"
    assert notes(app) == ["Buy 2 litres of milk"]  # as transcribed, less one final full stop (D-017)
    assert ok and frames == [b"RIFF" + result["reply"].encode()]
    assert app.synth.said == [(result["reply"], "en_US-amy-medium", 1.0)]
    assert history(app.client)[0]["source"] == "voice"
    assert app.check.calls == 1


def test_the_hints_are_every_name_and_mishearing(tmp_path: Path, check: Check) -> None:
    people = tmp_path / "personalities"
    shutil.copytree(ROOT / "personalities", people)
    shutil.copytree(people / "jarvis", people / "friday")
    yaml = (people / "friday" / "personality.yaml").read_text("utf-8")
    yaml = yaml.replace("name: Jarvis", "name: Friday\nalso_heard_as: [Fryday]")
    (people / "friday" / "personality.yaml").write_text(yaml, "utf-8")
    with running(tmp_path, personalities_dir=people) as client:
        stt = FakeStt("Friday, what time is it?")
        client.app.state.models = models(stt)  # type: ignore[attr-defined]
        with connect(client) as socket:
            result = speak(socket, "c1")
    assert (result["action"], result["personality"]) == ("clock.time", "friday")
    assert sorted(stt.hints) == ["Friday", "Fryday", "Jarvis", "Yuki"]
    assert "turn on" in stt.commands and not any("{" in phrase for phrase in stt.commands)


@pytest.mark.parametrize("said", ["what time is it", "hey Jarvis what time is it", "note buy milk"])
def test_speech_without_a_name_at_the_start_runs_nothing(app: App, said: str) -> None:
    app.stt.texts = [said]
    with connect(app.client) as socket:
        result = speak(socket, "c1")
    assert result["status"] == "unknown" and "name" in result["reply"]
    assert notes(app) == []


def test_another_voice_runs_nothing_and_nothing_said_is_kept(app: App, caplog: pytest.LogCaptureFixture) -> None:
    app.stt.texts = ["Jarvis, note the secret password"]
    app.check.accept = False
    with connect(app.client) as socket:
        result = speak(socket, "c1")
    assert (result["status"], result["reply"], result["heard"]) == ("rejected", REJECTED, None)
    assert notes(app) == []
    row = history(app.client)[0]
    assert (row["status"], row["heard_text"], row["result"]) == ("rejected", None, "rejected")
    assert "password" not in str(history(app.client))
    assert "clip_checked" in caplog.text and "password" not in caplog.text


def test_with_the_real_check_and_no_voice_profile_nothing_runs(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        client.app.state.models = models(FakeStt("Jarvis, note buy milk"))  # type: ignore[attr-defined]
        with connect(client) as socket:
            assert speak(socket, "c1")["status"] == "rejected"
        assert query(client, "SELECT * FROM notes") == []


@pytest.mark.parametrize("error", [ModelUnavailable("speaker"), RuntimeError("broken")])
def test_a_check_that_errors_runs_nothing(app: App, error: Exception) -> None:
    app.stt.texts = ["Jarvis, note buy milk"]
    app.check.error = error
    with connect(app.client) as socket:
        assert speak(socket, "c1")["reply"] == REJECTED
    assert notes(app) == []


def test_a_check_that_takes_too_long_runs_nothing(tmp_path: Path, check: Check) -> None:
    check.delay = 30
    config = Config(voice_check=VoiceCheckConfig(timeout_s=0.1))
    with running(tmp_path, config=config) as client:
        client.app.state.models = models(FakeStt("Jarvis, note buy milk"))  # type: ignore[attr-defined]
        with connect(client) as socket:
            assert speak(socket, "c1")["reply"] == REJECTED
        assert query(client, "SELECT * FROM notes") == []


def test_the_check_runs_beside_transcription_and_nothing_runs_before_it_passes(app: App) -> None:
    """R-077 and R-078: the check ends only after transcription has started, and the handler has not run by then."""
    seen: list[object] = []

    async def while_checking() -> None:
        assert await asyncio.to_thread(app.stt.started.wait, 5), "transcription did not start beside the check"
        await asyncio.sleep(0.3)  # the words are ready long before the check passes
        seen.append(list(calls()))

    app.check.before.append(while_checking)
    app.stt.texts = ["Jarvis, turn lamp on"]
    with connect(app.client) as socket:
        assert speak(socket, "c1")["status"] == "ok"
    assert seen == [[]] and calls() == [("on", "lamp")]


@pytest.mark.parametrize("data", [b"", recording(speech=0, silence=2), recording("audio/webm;codecs=opus", 0, 0.2)])
def test_an_empty_or_silent_clip_asks_again_and_runs_no_model(app: App, data: bytes) -> None:
    with connect(app.client) as socket:
        asked = typed(socket, "c1", "launch rocket")
        mime = "audio/webm" if data[:4] == b"\x1aE\xdf\xa3" else "audio/mp4"
        result = speak(socket, "c2", data, mime)
        assert (result["status"], result["reply"], result["confirm"]) == ("rejected", SAY_AGAIN, None)
        assert app.stt.calls == 0 and app.check.calls == 0
        assert len(history(app.client)) == 1
        # the question is still there
        tap = {"type": "confirm", "id": "c3", "confirm_id": asked["confirm"]["id"], "answer": "yes"}
        socket.send_json(tap)
        assert answer(socket, "c3")["reply"] == "Launched."


def test_an_empty_transcript_asks_again(app: App) -> None:
    app.stt.texts = ["  "]
    with connect(app.client) as socket:
        assert speak(socket, "c1")["reply"] == SAY_AGAIN
    assert history(app.client) == []


@pytest.mark.parametrize("data", [b"not audio" * 100, b"\x00" * 5000])
def test_bytes_that_are_not_audio_are_refused_and_the_socket_lives(app: App, data: bytes) -> None:
    with connect(app.client) as socket:
        error = speak(socket, "c1", data)
        assert (error["type"], error["code"], error["message"]) == ("error", "bad_request", UNREADABLE)
        socket.send_json({"type": "ping"})
        assert socket.receive_json() == {"type": "pong"}
    assert app.stt.calls == 0


def test_a_clip_past_the_limit_is_too_large(tmp_path: Path, check: Check) -> None:
    config = Config(limits=LimitsConfig(clip_seconds=1))
    with running(tmp_path, config=config) as client:
        stt = FakeStt("Jarvis, what time is it")
        client.app.state.models = models(stt)  # type: ignore[attr-defined]
        with connect(client) as socket:
            assert speak(socket, "c1", recording(speech=1.5))["status"] == "ok"  # the second of grace
            error = speak(socket, "c2", recording(speech=3))
    assert (error["code"], error["message"]) == ("too_large", TOO_LONG)
    assert stt.calls == 1


def test_without_speech_to_text_voice_is_not_set_up(app: App) -> None:
    app.stt.error = ModelUnavailable("no files")
    with connect(app.client) as socket:
        assert speak(socket, "c1")["message"] == NOT_SET_UP
        app.client.app.state.models = None  # type: ignore[attr-defined]
        assert speak(socket, "c2")["message"] == NOT_SET_UP


def test_a_transcription_that_fails_runs_nothing(app: App) -> None:
    app.stt.error = RuntimeError("boom")
    with connect(app.client) as socket:
        assert speak(socket, "c1")["message"] == "Something went wrong."
    assert history(app.client) == []


@pytest.mark.parametrize("said", ["Yes.", "Jarvis, yes."])
def test_a_spoken_yes_from_an_accepted_clip_runs_once(app: App, said: str) -> None:
    app.stt.texts = [said]
    with connect(app.client) as socket:
        typed(socket, "c1", "launch rocket")
        app.clock.advance(1)
        assert speak(socket, "c2")["reply"] == "Launched."
        app.clock.advance(1)
        assert speak(socket, "c3")["status"] == "unknown"
    assert calls() == [("launch",)]


@pytest.mark.parametrize(("speech", "accept"), [(1.5, True), (0.5, True), (0.5, False)])
def test_a_spoken_yes_on_another_connection_runs_nothing(app: App, speech: float, accept: bool) -> None:
    """D-064, also for a yes too short to check: no tap prompt for a question this page was never asked."""
    app.stt.texts = ["yes"]
    with connect(app.client) as asker:
        typed(asker, "c1", "launch rocket")
        app.clock.advance(1)
        app.check.accept = accept
        with connect(app.client) as other:
            result = speak(other, "c2", recording(speech=speech))
        assert result["confirm"] is None
        assert result["reply"] == (NOT_HERE if accept else REJECTED)
    assert calls() == []


def test_bl07_a_yes_recorded_before_the_question_does_not_count(app: App) -> None:
    app.stt.texts = ["yes"]
    with connect(app.client) as socket:
        start(socket, "c1")
        app.clock.advance(1)
        typed(socket, "c2", "launch rocket")
        end(socket, "c1", recording())
        socket.send_json({"type": "ping"})
        result = answer(socket, "c1")
    # the page was not showing it, so it is said again beside the buttons (D-069)
    assert (result["status"], result["reply"]) == ("confirm", f"{NOT_ASKED_YET} Are you sure?")
    assert calls() == []


@pytest.mark.parametrize("accept", [True, False], ids=["r199-accepted", "ac09-refused-by-the-check"])
def test_bl17_ac09_a_short_yes_in_a_long_clip_asks_for_a_tap(app: App, accept: bool) -> None:
    """Speech is under a second although the clip is several: silence does not count."""
    short = recording(speech=0.5, silence=3)
    assert 0 < speech_in(short, "audio/mp4") < 1
    app.stt.texts = ["yes"]
    app.check.accept = accept
    with connect(app.client) as socket:
        asked = typed(socket, "c1", "launch rocket")
        app.clock.advance(1)
        result = speak(socket, "c2", short)
        assert (result["status"], result["reply"]) == ("confirm", TOO_SHORT)
        assert result["confirm"] == asked["confirm"] and calls() == []
        socket.send_json({"type": "confirm", "id": "c3", "confirm_id": asked["confirm"]["id"], "answer": "yes"})
        assert answer(socket, "c3")["reply"] == "Launched."
    assert calls() == [("launch",)]


def test_a_refused_clip_keeps_the_question(app: App) -> None:
    app.check.accept = False
    with connect(app.client) as socket:
        asked = typed(socket, "c1", "launch rocket")
        app.clock.advance(1)
        assert speak(socket, "c2")["status"] == "rejected"
        socket.send_json({"type": "confirm", "id": "c3", "confirm_id": asked["confirm"]["id"], "answer": "yes"})
        assert answer(socket, "c3")["reply"] == "Launched."


def test_a_connection_dropped_mid_upload_runs_nothing(app: App) -> None:
    app.stt.texts = ["Jarvis, turn lamp on"]
    with connect(app.client) as socket:
        start(socket, "c1")
        socket.send_bytes(recording()[:2000])
    with connect(app.client) as socket:
        socket.send_json({"type": "ping"})
        assert socket.receive_json() == {"type": "pong"}
    assert calls() == [] and history(app.client) == [] and app.stt.calls == 0
    assert app.client.app.state.ws_usage.clips == 0  # type: ignore[attr-defined]


def test_a_connection_dropped_after_the_clip_ended_runs_it_once(app: App) -> None:
    app.stt.texts = ["Jarvis, turn lamp on"]
    app.check.delay = 0.3
    with connect(app.client) as socket:
        start(socket, "c1")
        end(socket, "c1", recording())
        socket.send_json({"type": "ping"})
        assert socket.receive_json() == {"type": "pong"}
    deadline = time.monotonic() + 5
    while not history(app.client) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert calls() == [("on", "lamp")] and len(history(app.client)) == 1


def test_no_audio_is_written_anywhere(app: App, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """R-184: after a success, a rejection and a failure."""
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    app.stt.texts = ["Jarvis, note buy milk"]
    data = recording()
    with connect(app.client) as socket:
        speak(socket, "c1", data)
        app.check.accept = False
        speak(socket, "c2", data)
        app.check.accept = True
        app.stt.error = RuntimeError("boom")
        speak(socket, "c3", data)
    assert list(temp.iterdir()) == []
    kept = tmp_path / "data" / "audio"  # the set lines the app speaks, which may stay (R-096)
    files = {
        path.name.split(".")[0] for path in (tmp_path / "data").rglob("*") if path.is_file() and path.parent != kept
    }
    assert files == {"jarvis"}
    assert all(path.read_bytes().startswith(b"RIFF") and b"milk" not in path.read_bytes() for path in kept.glob("*"))
    for table in query(app.client, "SELECT name FROM sqlite_master WHERE type = 'table'"):
        for row in query(app.client, f"SELECT * FROM {table['name']}"):
            assert not any(isinstance(value, bytes) for value in row.values())


@pytest.mark.parametrize(("accept", "data", "times"), [(True, None, 1), (False, None, 0), (True, b"", 0)])
def test_the_session_is_extended_only_by_an_accepted_clip(
    app: App, monkeypatch: pytest.MonkeyPatch, accept: bool, data: bytes | None, times: int
) -> None:
    touched: list[auth.Session] = []

    async def touch(session: auth.Session) -> None:
        touched.append(session)

    monkeypatch.setattr(auth, "touch", touch)
    app.stt.texts = ["Jarvis, what time is it"]
    app.check.accept = accept
    with connect(app.client) as socket:
        speak(socket, "c1", data)
    assert len(touched) == times


def test_nothing_is_spoken_for_a_personality_whose_engine_is_missing(app: App) -> None:
    app.stt.texts = ["Yuki, what time is it"]
    with connect(app.client) as socket:
        assert speak(socket, "c1")["personality"] == "yuki"
        socket.send_json({"type": "ping"})
        assert socket.receive_json() == {"type": "pong"}
    assert app.synth.said == []
