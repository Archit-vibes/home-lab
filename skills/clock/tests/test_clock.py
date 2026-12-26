from datetime import UTC, datetime
from pathlib import Path

import pytest

from core.config import Config
from tests.fakes.app import FakeClock, running, say


@pytest.mark.parametrize(
    ("moment", "reply"),
    [
        (datetime(2027, 1, 1, 4, 30, tzinfo=UTC), "It's 10:00 am."),
        (datetime(2027, 1, 1, 6, 30, tzinfo=UTC), "It's 12:00 pm."),
        (datetime(2027, 1, 1, 18, 35, tzinfo=UTC), "It's 12:05 am."),
    ],
)
def test_time_is_local_to_the_minute(tmp_path: Path, moment: datetime, reply: str) -> None:
    with running(tmp_path, FakeClock(moment)) as client:
        assert say(client, "what time is it")["reply"] == reply


def test_date_is_the_local_day(tmp_path: Path) -> None:
    # 00:10 in Kolkata, while UTC is still the day before.
    with running(tmp_path, FakeClock(datetime(2027, 3, 4, 18, 40, tzinfo=UTC))) as client:
        assert say(client, "what's the date")["reply"] == "It's Friday, 5 March 2027."


def test_the_configured_zone_changes_the_reply(tmp_path: Path) -> None:
    config = Config(timezone="UTC")
    with running(tmp_path, FakeClock(timezone="UTC"), config=config) as client:
        assert say(client, "what time is it")["reply"] == "It's 4:30 am."
