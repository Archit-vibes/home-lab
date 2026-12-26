"""The command the Docker image runs, with the shipped skills, personalities and config layout."""

from __future__ import annotations

from tests.integration.harness import Server


def test_the_shipped_app_starts_works_and_survives_a_crash(stopped: Server) -> None:
    stopped.start_entry_point()
    page = stopped.socket()
    assert page.ask("c1", "note from the page")["reply"] == "Noted."
    assert stopped.say("Yuki, read my last note")["reply"] == "Your last note: from the page"
    assert stopped.say("who answers")["status"] == "unknown"  # the lab skill is not in the shipped folder
    assert stopped.socket(origin="http://evil.example").close_code() == 4403
    stopped.kill()
    stopped.start_entry_point()
    stopped.assert_intact()
    assert stopped.say("read my last note")["personality"] == "yuki"
    assert stopped.notes() == ["from the page"]
