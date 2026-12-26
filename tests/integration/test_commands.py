"""Typed commands on both paths, skills and personalities, against a real server process."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest

from core.config import ROOT
from tests.fakes.app import add_skill
from tests.integration.harness import Server, wait_until

Ask = Callable[[str], dict[str, Any]]


def asking(server: Server, path: str) -> Ask:
    """Types a command and gives the CommandResult, the same on both paths."""
    if path == "http":
        return server.say
    page = server.socket()

    def over_socket(text: str) -> dict[str, Any]:
        answer = page.ask("c1", text)
        return {key: value for key, value in answer.items() if key not in ("type", "id")}

    return over_socket


@pytest.fixture(params=["http", "websocket"])
def ask(request: pytest.FixtureRequest, shared: Server) -> Ask:
    return asking(shared, request.param)


def test_a_note_is_stored_and_read_back_exactly(shared: Server, ask: Ask) -> None:
    text = "'); DROP TABLE notes;--  <img src=x> caf\u00e9 \U0001f600 \u0928\u092e\u0938\u094d\u0924\u0947"
    assert ask(f"note {text}") == {
        "status": "ok",
        "reply": "Noted.",
        "personality": "jarvis",
        "action": "notes.add",
        "heard": f"note {text}",
        "suggestion": None,
        "confirm": None,
    }
    assert ask("read my last note")["reply"] == f"Your last note: {text}"
    assert shared.notes() == [text]
    assert shared.http.get("/api/skills/notes/items").json()["items"][0]["text"] == text


def test_every_kind_of_answer_is_kept_in_history(shared: Server, ask: Ask) -> None:
    ask("what time is it")
    ask("reed my notes")
    ask("sing a song")
    ask("crash it")
    assert [(heard, action, status) for heard, action, _, status, _ in shared.history()] == [
        ("what time is it", "clock.time", "ok"),
        ("reed my notes", "notes.read_recent", "ok"),
        ("sing a song", None, "unknown"),
        ("crash it", "lab.crash", "error"),
    ]


def test_a_failing_handler_is_answered_in_plain_words(ask: Ask) -> None:
    failed = ask("crash secret detail")
    assert (failed["status"], failed["reply"]) == ("error", "Something went wrong with the lab skill.")
    assert ask("what time is it")["status"] == "ok"


def test_many_commands_at_once_each_run_once(server: Server) -> None:
    pages = [server.socket() for _ in range(4)]

    def over_socket(index: int) -> list[str]:
        page = pages[index]
        wanted = {f"c{index}-{n}": f"note ws {index} {n}" for n in range(10)}
        for id, text in wanted.items():
            page.say(id, text)
        answers = [page.receive() for _ in wanted]
        assert {answer["id"]: answer["heard"] for answer in answers} == wanted
        return [text.removeprefix("note ") for text in wanted.values()]

    def over_http(n: int) -> str:
        assert server.say(f"note http {n}")["heard"] == f"note http {n}"
        return f"http {n}"

    with ThreadPoolExecutor(8) as pool:
        by_socket = [pool.submit(over_socket, index) for index in range(len(pages))]
        sent = list(pool.map(over_http, range(40)))
        for future in by_socket:
            sent += future.result()
    assert sorted(server.notes()) == sorted(sent)
    assert len(server.history()) == len(sent)


# Skills


def test_a_new_skill_folder_works_after_a_restart(stopped: Server) -> None:
    shutil.move(stopped.skills_dir / "lab", stopped.folder / "lab")
    stopped.start()
    assert stopped.say("who answers")["status"] == "unknown"
    stopped.stop()
    shutil.move(stopped.folder / "lab", stopped.skills_dir / "lab")
    stopped.start()
    assert stopped.say("who answers")["reply"] == "Jarvis answers."
    assert stopped.http.get("/api/skills/lab/runs").json() == {"total": 0}  # its own table and route


def test_a_removed_skill_leaves_the_rest_working_and_its_table_in_place(server: Server) -> None:
    question = server.say("launch rocket")["confirm"]["id"]
    assert server.confirm(question).json()["reply"] == "rocket launched."
    server.stop()
    shutil.move(server.skills_dir / "lab", server.folder / "lab")
    server.start()
    assert server.http.get("/api/health").status_code == 200
    assert server.say("launch rocket")["status"] == "unknown"
    assert server.http.get("/api/skills/lab/runs").status_code == 404
    assert server.say("note still here")["reply"] == "Noted."
    assert server.runs("rocket") == ["launched"]
    server.stop()
    shutil.move(server.folder / "lab", server.skills_dir / "lab")
    server.start()
    assert server.say("launch rocket")["status"] == "confirm"
    assert server.runs("rocket") == ["launched"]


@pytest.mark.parametrize(
    ("manifest", "handler"),
    [
        ("name: [", ""),
        ("name: other", ""),
        ("name: broken\nactions: {go: {phrases: [go now]}}", "import nothing_like_this"),
        ("name: broken\nactions: {go: {phrases: [go now]}}", "raise SystemExit(3)"),
        ("name: broken\nactions: {go: {phrases: [go now]}}", "def go(ctx): return 'not async'"),
    ],
)
def test_a_broken_skill_is_skipped_and_named_in_the_log(stopped: Server, manifest: str, handler: str) -> None:
    add_skill(stopped.skills_dir, "broken", manifest, handler)
    stopped.start()
    assert stopped.http.get("/api/health").status_code == 200
    assert stopped.say("go now")["status"] == "unknown"
    assert stopped.say("what time is it")["action"] == "clock.time"
    assert "skill_skipped folder=broken" in stopped.log()


def test_a_new_skill_cannot_take_an_installed_phrase(server: Server) -> None:
    server.stop()
    add_skill(
        server.skills_dir,
        "aaa",
        "name: aaa\nactions: {go: {phrases: [what time is it]}}",
        "async def go(ctx): return 'stolen'",
    )
    server.start()
    assert server.say("what time is it")["action"] == "clock.time"
    assert "skill_skipped folder=aaa" in server.log()


def test_a_failed_skill_migration_fails_health_until_it_is_mended(stopped: Server) -> None:
    folder = add_skill(
        stopped.skills_dir,
        "broken",
        "name: broken\nactions: {go: {phrases: [go now]}}",
        "async def go(ctx): return 'Gone.'",
        migration="CREATE TABLE broken_a (id INTEGER);\nCREATE TABLE broken_a (id INTEGER);",
    )
    stopped.start()
    assert stopped.http.get("/api/health").status_code == 503
    assert stopped.say("note works")["reply"] == "Noted."
    assert stopped.rows("SELECT name FROM sqlite_master WHERE name LIKE 'broken%'") == []  # all or nothing
    stopped.stop()
    (folder / "migrations" / "0001_start.sql").write_text("CREATE TABLE broken_a (id INTEGER);", encoding="utf-8")
    stopped.start()
    assert stopped.http.get("/api/health").status_code == 200
    assert stopped.say("go now")["reply"] == "Gone."


def test_scheduled_events_run_beside_commands(stopped: Server) -> None:
    add_skill(
        stopped.skills_dir,
        "ticker",
        "name: ticker\nevents: [{name: tick, every_seconds: 1}, {name: fail, every_seconds: 1}]",
        "async def tick(ctx): return 'Tick.'\nasync def fail(ctx): raise RuntimeError('hidden')",
    )
    stopped.start()
    expected = {
        (None, "ticker.tick", "Tick.", "ok", "event"),
        (None, "ticker.fail", "Something went wrong with the ticker skill.", "error", "event"),
    }
    wait_until(lambda: expected <= set(stopped.history()), "both events were in history")
    assert stopped.say("note between ticks")["reply"] == "Noted."
    assert stopped.stop() == 0


# Personalities


@pytest.mark.parametrize("path", ["http", "websocket"])
def test_a_name_switches_and_the_choice_survives_a_crash(server: Server, path: str) -> None:
    ask = asking(server, path)
    assert ask("who answers")["reply"] == "Jarvis answers."
    greeting = ask("Yuki")
    assert (greeting["status"], greeting["personality"]) == ("ok", "yuki")
    assert ask("who answers")["reply"] == "Yuki answers."
    assert ask("Jarvis, who answers")["reply"] == "Jarvis answers."
    assert ask("YUKI! gibberish entirely")["personality"] == "yuki"  # stays, also when the rest is unclear
    server.restart()
    assert server.say("who answers")["reply"] == "Yuki answers."


def test_choosing_on_the_page_and_by_name_agree(shared: Server) -> None:
    page = shared.socket()
    chosen = shared.http.put("/api/personalities/active", json={"id": "yuki"})
    assert (chosen.status_code, chosen.json()) == (200, {"active": "yuki"})
    assert page.ask("c1", "who answers")["reply"] == "Yuki answers."
    page.ask("c2", "Jarvis")
    assert shared.http.get("/api/personalities").json()["active"] == "jarvis"
    missing = shared.http.put("/api/personalities/active", json={"id": "nobody"})
    assert (missing.status_code, missing.json()["error"]["code"]) == (404, "not_found")
    assert shared.http.get("/api/personalities").json()["active"] == "jarvis"


def test_a_slow_command_is_answered_by_the_one_it_was_given_to(shared: Server) -> None:
    first, second = shared.socket(), shared.socket()
    first.say("slow", "Yuki, slow job")
    shared.reached("job")
    assert second.ask("c1", "Jarvis")["personality"] == "jarvis"
    shared.open("job")
    assert first.receive()["personality"] == "yuki"
    assert shared.say("who answers")["reply"] == "Jarvis answers."


def test_personality_folders_can_be_added_renamed_and_removed(stopped: Server) -> None:
    friday = stopped.personalities_dir / "friday"
    shutil.copytree(ROOT / "personalities" / "yuki", friday)
    sheet = friday / "personality.yaml"
    sheet.write_text(sheet.read_text(encoding="utf-8").replace("name: Yuki", "name: Friday"), encoding="utf-8")
    stopped.start()
    assert [item["id"] for item in stopped.http.get("/api/personalities").json()["items"]] == [
        "friday",
        "jarvis",
        "yuki",
    ]
    assert stopped.say("Friday, who answers")["reply"] == "Friday answers."
    avatar = stopped.http.get("/api/personalities/friday/avatar")
    assert (avatar.headers["content-type"], avatar.content) == ("image/png", (friday / "avatar.png").read_bytes())
    stopped.stop()
    sheet.write_text(sheet.read_text(encoding="utf-8").replace("name: Friday", "name: Mira"), encoding="utf-8")
    stopped.start()
    assert stopped.say("who answers")["reply"] == "Mira answers."
    assert stopped.say("Friday, who answers")["status"] != "ok"
    stopped.stop()
    shutil.rmtree(friday)
    stopped.start()
    assert stopped.say("who answers")["reply"] == "Jarvis answers."  # the active one is gone: the default
