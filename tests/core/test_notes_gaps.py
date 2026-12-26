"""Notes with a bad `skills.notes.read_count`: the config's counts are above zero (contracts section 2)."""

from pathlib import Path

from core.config import Config
from tests.fakes.app import running, say


def test_a_read_count_of_zero_never_claims_there_are_no_notes(tmp_path: Path) -> None:
    config = Config(skills={"notes": {"read_count": 0}})
    with running(tmp_path, config=config) as client:
        say(client, "note buy milk")
        assert say(client, "read my notes")["reply"] != "You have no notes."
