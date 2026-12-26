"""Private text, handler errors and crashes reach no log and, for private actions, no history (contracts 5, 6)."""

import asyncio
import logging
from pathlib import Path

import pytest

from core.config import Config
from tests.fakes.app import add_skill, history, running, say
from tests.fakes.demo_skill import with_demo

ROUTES = """
from fastapi import APIRouter

router = APIRouter()


@router.get("/crash")
async def crash():
    raise RuntimeError("marker-route")
"""


def everything_logged(caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]) -> str:
    captured = capfd.readouterr()
    return caplog.text + captured.out + captured.err


def test_private_words_reach_neither_log_nor_history(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    caplog.set_level(logging.DEBUG, logger="jarvis")
    skills = with_demo(tmp_path)
    add_skill(skills, "web", "name: web\n", "", routes=ROUTES)
    config = Config(skills={"demo": {"word": "marker-answer"}})
    with running(tmp_path, skills_dir=skills, config=config) as client:
        for text in [
            "plan marker-title on monday at 5 pm",
            "yes",
            "plan fail marker-fail on monday at 5 pm",
            "yes",
            "plan crash marker-crash on monday at 5 pm",
            "yes",
            "plan refuse marker-refused on monday at 5 pm",
            "plan marker-day on someday at 5 pm",
            "plan marker-slip on monday",
            "peek at secrets",
            "whisper marker-whisper",
        ]:
            say(client, text)
        stored = str(history(client))
        assert client.get("/api/skills/web/crash").status_code == 500
        assert client.get("/api/skills/web/crash").json()["error"]["code"] == "error"
        say(client, "explode marker-public")
    logged = everything_logged(caplog, capfd)
    assert "marker-" not in logged
    assert "marker-" not in stored
    assert "skill_failed skill=demo error_type=RuntimeError" in logged
    assert "unhandled_error error_type=RuntimeError" in logged


@pytest.mark.parametrize("name", ["uvicorn.error", "apscheduler.executors.default", "asyncio", "some.library"])
def test_third_party_log_lines_lose_their_text(tmp_path: Path, caplog: pytest.LogCaptureFixture, name: str) -> None:
    with running(tmp_path):
        try:
            raise ValueError("marker-message")
        except ValueError:
            logging.getLogger(name).exception("about marker-msg %s", "marker-arg", extra={})
    assert "marker-" not in caplog.text
    assert f"third_party logger={name}" in caplog.text
    assert "error_type=ValueError" in caplog.text


def test_access_log_is_off(tmp_path: Path) -> None:
    with running(tmp_path):
        assert logging.getLogger("uvicorn.access").disabled


def test_a_lost_task_exception_is_not_printed(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with running(tmp_path) as client:

        async def lose_one() -> None:
            loop = asyncio.get_running_loop()
            loop.call_exception_handler({"message": "marker-context", "exception": RuntimeError("marker-lost")})

        assert client.portal is not None
        client.portal.call(lose_one)
    assert "marker-" not in caplog.text
