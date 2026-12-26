"""`ctx.http` against a misbehaving service on this machine: passed with a test service, never the real one."""

from __future__ import annotations

import socket

import pytest

from tests.integration.harness import Server
from tests.integration.service import Service


@pytest.mark.parametrize(
    ("name", "status", "reply"),
    [
        ("good", "ok", "all good"),
        ("locked", "error", "The service answered 401."),
        ("moved", "error", "The service answered 302."),  # redirects are not followed
        ("half", "error", "The service is offline."),
        ("bad", "error", "Something went wrong with the lab skill."),
    ],
)
def test_answers_of_every_kind(stopped: Server, service: Service, name: str, status: str, reply: str) -> None:
    stopped.config["skills"]["lab"]["service"] = service.url
    stopped.start()
    answer = stopped.say(f"fetch {name}")
    assert (answer["status"], answer["reply"]) == (status, reply)
    assert service.requests == [name]  # asked once: nothing is tried again


def test_a_slow_service_is_given_up_and_holds_up_nobody(stopped: Server, service: Service) -> None:
    stopped.config["outbound_timeout_s"] = 2
    stopped.config["skills"]["lab"]["service"] = service.url
    stopped.start()
    page = stopped.socket()
    page.say("slow", "fetch slow")
    assert service.asked.wait(30)
    page.say("c1", "what time is it")
    assert page.receive()["id"] == "c1"  # answered before the service was given up
    late = page.receive()
    assert (late["id"], late["status"], late["reply"]) == ("slow", "error", "The service is not responding.")
    assert service.requests == ["slow"]


def test_a_service_that_is_down(stopped: Server) -> None:
    with socket.socket() as closed:
        closed.bind(("127.0.0.1", 0))  # taken but not listening: connections are refused
        stopped.config["skills"]["lab"]["service"] = f"http://127.0.0.1:{closed.getsockname()[1]}"
        stopped.start()
        answer = stopped.say("fetch good")
    assert (answer["status"], answer["reply"]) == ("error", "The service is offline.")
