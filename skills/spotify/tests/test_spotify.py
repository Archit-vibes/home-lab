"""Spotify opens as a plain link on the device that asked."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.fakes.app import running, say


@pytest.mark.parametrize(
    "said, song, path",
    [
        ("play Blinding Lights", "Blinding Lights", "Blinding%20Lights"),
        ("Yuki, play Yellow by Coldplay on Spotify, please.", "Yellow by Coldplay", "Yellow%20by%20Coldplay"),
        ("Jarvis plays Zahir", "Zahir", "Zahir"),  # as "play" is often heard
        ("search Spotify for AC/DC & friends?", "AC/DC & friends", "AC%2FDC%20%26%20friends"),
        ("play तुम ही हो", "तुम ही हो", "%E0%A4%A4%E0%A5%81%E0%A4%AE%20%E0%A4%B9%E0%A5%80%20%E0%A4%B9%E0%A5%8B"),
    ],
)
def test_play_links_to_the_search(tmp_path: Path, said: str, song: str, path: str) -> None:
    with running(tmp_path) as client:
        result = say(client, said)
    assert (result["action"], result["reply"]) == ("spotify.play", f"Here's {song} on Spotify.")
    assert result["link"] == {"url": f"https://open.spotify.com/search/{path}", "label": "Open in Spotify"}


def test_open_spotify_and_nothing_else_has_a_link(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        assert say(client, "open Spotify")["link"]["url"] == "https://open.spotify.com/"
        assert "link" not in say(client, "what time is it")
        assert say(client, "note play the piano")["action"] == "notes.add"
