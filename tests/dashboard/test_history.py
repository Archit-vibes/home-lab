"""R-108: what GET /api/history lists."""

from pathlib import Path

import pytest

from tests.fakes.app import FakeClock, running, say
from tests.fakes.demo_skill import with_demo


def test_success_failure_and_unmatched_input_are_listed_newest_first(tmp_path: Path) -> None:
    clock = FakeClock()
    with running(tmp_path, clock, skills_dir=with_demo(tmp_path)) as client:
        say(client, "note alpha")
        clock.advance(1)
        say(client, "explode now")
        clock.advance(1)
        say(client, "sing a song")
        items = client.get("/api/history").json()["items"]
    assert [(i["heard_text"], i["status"], i["action"], i["source"]) for i in items] == [
        ("sing a song", "unknown", None, "typed"),
        ("explode now", "error", "demo.explode", "typed"),
        ("note alpha", "ok", "notes.add", "typed"),
    ]
    assert items[2]["result"] == "Noted."
    assert items[2]["created_at"] == "2027-01-01T04:30:00Z"
    assert items[0]["id"] > items[1]["id"] > items[2]["id"]


def test_unclear_private_input_is_listed_without_its_words(tmp_path: Path) -> None:
    with running(tmp_path, skills_dir=with_demo(tmp_path)) as client:
        say(client, "peek into my diary marker")
        (item,) = client.get("/api/history").json()["items"]
    assert item["heard_text"] is None
    assert "marker" not in str(item)


def test_the_limit(tmp_path: Path) -> None:
    with running(tmp_path) as client:
        for number in range(3):
            say(client, f"note {number}")
        items = client.get("/api/history?limit=2").json()["items"]
        assert [i["heard_text"] for i in items] == ["note 2", "note 1"]
        assert len(client.get("/api/history").json()["items"]) == 3


@pytest.mark.parametrize("limit", ["0", "201", "-1", "ten"])
def test_a_limit_out_of_range_is_refused(tmp_path: Path, limit: str) -> None:
    with running(tmp_path) as client:
        response = client.get(f"/api/history?limit={limit}")
    assert (response.status_code, response.json()["error"]["code"]) == (400, "bad_request")
