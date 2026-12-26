"""A spoken command against voice profiles made through set-up, with the real check and a fake speaker model."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.pipeline import REJECTED
from tests.fakes.app import PIN, query, running
from tests.fakes.faces import FakeSpeaker
from tests.fakes.speech import FakeStt, models, recording

from .socket import connect, speak


@pytest.fixture
def speaker() -> FakeSpeaker:
    return FakeSpeaker()


@pytest.fixture
def enrolled(tmp_path: Path, speaker: FakeSpeaker) -> Iterator[TestClient]:
    with running(tmp_path) as client:
        client.app.state.models = replace(models(FakeStt("Jarvis, note buy milk")), speaker=speaker)  # type: ignore[attr-defined]
        started = client.post("/api/enroll", json={"kind": "voice", "pin": PIN})
        assert started.status_code == 200, started.text
        id = started.json()["id"]
        headers = {"Content-Type": "audio/mp4", "X-Source": "phone"}
        for _ in range(started.json()["min"]):
            assert client.post(f"/api/enroll/{id}/sample", content=recording(), headers=headers).status_code == 200
        assert client.post(f"/api/enroll/{id}/finish").status_code == 200
        yield client


def said(client: TestClient) -> tuple[str, str, list[str]]:
    with connect(client) as socket:
        result = speak(socket, "c1")
    return result["status"], result["reply"], [row["text"] for row in query(client, "SELECT text FROM notes")]


def test_the_enrolled_voice_runs_its_command(enrolled: TestClient) -> None:
    status, _, notes = said(enrolled)
    assert (status, notes) == ("ok", ["buy milk"])


def test_another_voice_runs_nothing(enrolled: TestClient, speaker: FakeSpeaker) -> None:
    speaker.who = "stranger"
    assert said(enrolled) == ("rejected", REJECTED, [])


def test_profiles_of_another_model_accept_nobody(enrolled: TestClient, speaker: FakeSpeaker) -> None:
    speaker.model_id = "a-newer-model"
    assert said(enrolled) == ("rejected", REJECTED, [])


@pytest.mark.parametrize("failure", ["missing", "errors"])
def test_a_speaker_model_that_cannot_check_runs_nothing(
    enrolled: TestClient, speaker: FakeSpeaker, failure: str
) -> None:
    if failure == "missing":
        enrolled.app.state.models = replace(enrolled.app.state.models, speaker=None)  # type: ignore[attr-defined]
    else:
        speaker.embed = lambda audio: (_ for _ in ()).throw(RuntimeError("broken"))  # type: ignore[method-assign]
    assert said(enrolled) == ("rejected", REJECTED, [])
