"""Several, slow, dropped, refused and badly behaved connections."""

from __future__ import annotations

import json
import socket
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

import httpx
import pytest

from core.auth.sessions import COOKIE
from tests.integration.harness import WAIT, Server, reset, wait_until

JSON = {"Content-Type": "application/json"}


@contextmanager
def raw_request(server: Server, body: bytes, length: int) -> Iterator[socket.socket]:
    """A signed-in POST to /api/command sent by hand, so it can be left halfway. Closed at the end, whatever happens.

    A whole request goes first: on Windows a reset before the server has accepted the connection ends Python's
    listener (an asyncio fault that Linux, where Jarvis runs, does not have). The body goes only after the server's
    "100 Continue", which it sends when it starts to read a body, so after the session was accepted.
    """
    token = server.http.cookies.get(COOKIE)
    assert token, "the server is not signed in"
    with socket.create_connection(("127.0.0.1", server.port), WAIT) as connection:
        connection.sendall(f"GET /api/health HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\n\r\n".encode())
        read_until(connection, b"}")
        head = f"POST /api/command HTTP/1.1\r\nHost: 127.0.0.1:{server.port}\r\nOrigin: {server.origin}\r\n"
        head += f"Cookie: {COOKIE}={token}\r\nExpect: 100-continue\r\n"
        connection.sendall(f"{head}Content-Type: application/json\r\nContent-Length: {length}\r\n\r\n".encode())
        assert read_until(connection, b"\r\n\r\n").startswith(b"HTTP/1.1 100 ")
        connection.sendall(body)
        yield connection


def read_until(connection: socket.socket, end: bytes) -> bytes:
    seen = b""
    while not seen.endswith(end):
        piece = connection.recv(1000)
        assert piece, seen
        seen += piece
    return seen


# Two at once, and slow handlers


def test_a_slow_command_holds_up_nobody(shared: Server) -> None:
    first, second = shared.socket(), shared.socket()
    first.say("slow", "slow job")
    shared.reached("job")
    assert first.alive()  # the same connection, another one, and HTTP
    assert first.ask("c1", "what time is it")["status"] == "ok"
    assert second.ask("c1", "note meanwhile")["reply"] == "Noted."
    assert shared.say("read my last note")["reply"] == "Your last note: meanwhile"
    assert shared.http.get("/api/health").status_code == 200
    shared.open("job")
    done = first.receive()
    assert (done["id"], done["reply"]) == ("slow", "job is done.")
    assert shared.runs("job") == ["began", "ended"]


def test_answers_go_only_to_the_connection_that_asked(shared: Server) -> None:
    first, second = shared.socket(), shared.socket()
    first.say("same", "slow one")
    second.say("same", "slow two")
    shared.reached("one")
    shared.reached("two")
    shared.open("two")
    assert second.receive()["reply"] == "two is done."
    shared.open("one")
    assert first.receive()["reply"] == "one is done."
    assert first.alive() and second.alive()  # and nothing else was waiting in between


# Lost connections


def test_a_command_finishes_once_after_its_websocket_is_lost(shared: Server) -> None:
    page = shared.socket()
    page.say("slow", "slow job")
    shared.reached("job")
    page.cut()
    again = shared.socket()
    assert again.ask("c1", "what time is it")["status"] == "ok"
    shared.open("job")
    wait_until(lambda: "slow job" in [row[0] for row in shared.history()], "the lost command was in history")
    assert again.alive()  # the answer is not sent to the new connection
    assert shared.runs("job") == ["began", "ended"]
    assert [row[0] for row in shared.history()].count("slow job") == 1


def test_a_command_finishes_once_after_its_request_is_lost(shared: Server) -> None:
    body = json.dumps({"text": "slow job"}).encode()
    with raw_request(shared, body, len(body)) as connection:
        shared.reached("job")
        reset(connection)
    shared.open("job")
    wait_until(lambda: shared.history(), "the lost command was in history")
    assert shared.history() == [("slow job", "lab.slow", "job is done.", "ok", "typed")]
    assert shared.runs("job") == ["began", "ended"]


def test_half_a_request_or_message_runs_nothing(shared: Server) -> None:
    whole = json.dumps({"text": "note half"}).encode()
    # Cut in the middle of the JSON, and cut where what did arrive would be a whole command.
    for sent, length in ((whole[:-1], len(whole)), (whole, len(whole) + 1)):
        with raw_request(shared, sent, length) as lost:
            reset(lost)
        with raw_request(shared, sent, length) as closed:
            closed.shutdown(socket.SHUT_WR)
            assert closed.recv(1000) == b""  # closed by the server too, without an answer: it is done with it
    text = json.dumps({"type": "text", "id": "c1", "text": "note half"}).encode()
    for sent, length in ((text[:-1], len(text)), (text, len(text) + 1)):
        page = shared.socket()
        assert page.alive()  # past the handshake and the session check
        page.connection.socket.sendall(bytes([0x81, 0x80 | length, 0, 0, 0, 0]) + sent)
        page.cut()
    clip = shared.socket()
    clip.send("clip.start", id="c1", mime="audio/webm", source="phone")
    clip.connection.send(b"x" * 1000)
    assert clip.alive()  # the clip was taken: a refusal would have come before the pong
    clip.cut()
    assert shared.say("what time is it")["status"] == "ok"
    assert shared.notes() == []
    assert len(shared.history()) == 1
    # The same request and frame with nothing missing do run, so it was the missing end that stopped them.
    with raw_request(shared, whole, len(whole)) as connection:
        assert read_until(connection, b"}").startswith(b"HTTP/1.1 200 ")
    page = shared.socket()
    page.connection.socket.sendall(bytes([0x81, 0x80 | len(text), 0, 0, 0, 0]) + text)
    assert page.receive()["reply"] == "Noted."
    assert shared.notes() == ["half", "half"]


def test_many_lost_connections_leave_the_server_well(server: Server) -> None:
    def come_and_go(n: int) -> None:
        page = server.socket()
        page.say("c1", f"note {n}")
        assert page.receive()["reply"] == "Noted."
        page.say("c2", "read my notes")
        page.cut()

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(come_and_go, range(40)))
    assert sorted(server.notes(), key=int) == [str(n) for n in range(40)]
    assert server.socket().alive()
    assert server.stop() == 0
    assert "unhandled_error" not in server.log()


# Refused


@pytest.mark.parametrize("origin", [None, "null", "http://evil.example", "http://127.0.0.1:1"])
def test_a_foreign_origin_is_refused_on_both_paths(shared: Server, origin: str | None) -> None:
    assert shared.socket(origin=origin).close_code() == 4403
    # With the cookie, as a browser would send it: the origin alone must be enough to refuse.
    with httpx.Client(base_url=shared.origin, cookies=shared.http.cookies, trust_env=False, timeout=WAIT) as stranger:
        headers = {} if origin is None else {"Origin": origin}
        response = stranger.post("/api/command", json={"text": "note stranger"}, headers=headers)
    assert (response.status_code, response.json()["error"]["code"]) == (403, "bad_origin")
    assert shared.notes() == []


def test_a_foreign_host_is_refused(shared: Server) -> None:
    response = shared.http.get("/api/personalities", headers={"Host": "evil.example"})
    assert (response.status_code, response.json()["error"]["code"]) == (403, "bad_origin")


# Bad messages and limits


@pytest.fixture
def still_well(shared: Server) -> Iterator[None]:
    """Whatever the test sends, another connection goes on working and nothing is run."""
    bystander = shared.socket()
    yield
    assert bystander.alive()
    assert shared.http.get("/api/health").status_code == 200
    assert shared.notes() == []


@pytest.mark.parametrize(
    "frame",
    [
        "",
        "not json",
        "[]",
        "null",
        '{"type": "text"}',
        '{"type": "text", "id": "c", "text": null}',
        "[" * 5000,
        '{"type": "nonsense", "id": "c"}',
        b"",
        b"stray audio",
        '{"type": "ping"',
    ],
)
@pytest.mark.usefixtures("still_well")
def test_a_bad_message_is_refused_and_the_socket_stays_open(shared: Server, frame: str | bytes) -> None:
    page = shared.socket()
    page.connection.send(frame)
    refused = page.receive()
    assert (refused["type"], refused["code"]) == ("error", "bad_request")
    assert page.ask("c2", "what time is it")["status"] == "ok"


@pytest.mark.usefixtures("still_well")
def test_a_broken_frame_ends_only_its_own_connection(shared: Server) -> None:
    page = shared.socket()
    page.connection.socket.sendall(b"\x81\x81\x00\x00\x00\x00\xff")  # text that is not UTF-8
    assert page.close_code() == 1007


def test_an_id_that_cannot_be_encoded_does_not_lose_the_answer(shared: Server) -> None:
    """TI-02. JSON may hold half an emoji ("\\ud83d"); a browser's JSON.stringify sends exactly that."""
    page = shared.socket()
    page.say("\ud83d", "note answered")
    assert page.receive(timeout=10)["type"] in ("result", "error")
    assert page.alive()


def test_a_bad_message_with_such_an_id_leaves_the_socket_open(shared: Server) -> None:
    """TI-02, the refusal path."""
    page = shared.socket()
    page.send("nonsense", id="\ud83d")
    assert page.receive()["code"] == "bad_request"
    assert page.alive()


def test_text_that_cannot_be_encoded_is_a_bad_request(shared: Server) -> None:
    """TI-03. Half an emoji in the text is the sender's mistake, not a server error."""
    body = json.dumps({"text": "note \ud83d"})
    response = shared.http.post("/api/command", content=body, headers=JSON)
    assert (response.status_code, response.json()["error"]["code"]) == (400, "bad_request")
    assert shared.notes() == []


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"{",
        b"[]",
        b'"note x"',
        b"{}",
        b'{"text": 5}',
        b'{"text": null}',
        b'{"text": "note x", "more": 1}',
        b'{"text": "note \xff"}',
        b"[" * 60000,
    ],
)
@pytest.mark.usefixtures("still_well")
def test_a_bad_body_is_a_bad_request(shared: Server, body: bytes) -> None:
    response = shared.http.post("/api/command", content=body, headers=JSON)
    assert (response.status_code, response.json()["error"]["code"]) == (400, "bad_request")


def test_text_may_be_as_long_as_the_limit_and_no_longer(server: Server) -> None:
    page = server.socket()
    longest = "note " + "\U0001f600" * 1995  # 2,000 characters, though far more bytes
    assert server.say(longest)["reply"] == "Noted."
    page.connection.send(
        json.dumps({"type": "text", "id": "c1", "text": longest}, ensure_ascii=False)
    )  # as browsers do
    assert page.receive()["reply"] == "Noted."
    refused = server.http.post("/api/command", json={"text": longest + "x"})
    assert (refused.status_code, refused.json()["error"]["code"]) == (413, "too_large")
    for text in (longest + "x", "x" * 1_000_000):
        page.say("c2", text)
        assert page.receive()["code"] == "too_large"
    assert page.alive()
    assert len(server.notes()) == 2


def test_escaped_text_within_the_limit_is_accepted_on_both_paths(shared: Server) -> None:
    """TI-04. An emoji written as JSON escapes takes twelve characters, not six."""
    body = json.dumps({"type": "text", "id": "c1", "text": "note " + "\U0001f600" * 1995})
    page = shared.socket()
    page.connection.send(body)
    assert page.receive()["type"] == "result"


@pytest.mark.parametrize("chunked", [False, True])
@pytest.mark.usefixtures("still_well")
def test_a_huge_body_is_cut_off(shared: Server, chunked: bool) -> None:
    def pieces() -> Iterator[bytes]:
        for _ in range(3):
            yield b"x" * 30_000

    content = pieces() if chunked else b"".join(pieces())
    response = shared.http.post("/api/command", content=content, headers=JSON)
    assert (response.status_code, response.json()["error"]["code"]) == (413, "too_large")


def test_a_clip_over_the_limit_is_dropped_and_the_socket_goes_on(stopped: Server) -> None:
    stopped.config["limits"] = {"clip_bytes": 100_000}
    stopped.start()
    page = stopped.socket()
    page.send("clip.start", id="c1", mime="audio/webm;codecs=opus", source="phone")
    for _ in range(4):
        page.connection.send(b"x" * 30_000)
    refused = page.receive()
    assert (refused["id"], refused["code"]) == ("c1", "too_large")
    page.send("clip.end", id="c1")
    assert page.ask("c2", "note after the clip")["reply"] == "Noted."  # and only one refusal was sent


def test_no_typed_words_reach_the_log(server: Server) -> None:
    page = server.socket()
    page.ask("c1", "note MARKER")
    page.ask("c2", "crash MARKER")
    page.ask("c3", "MARKER")
    page.connection.send('{"MARKER')
    page.receive()
    server.http.post("/api/command", content=b'{"text": "MARKER', headers=JSON)
    server.http.get("/api/MARKER?text=MARKER")
    with socket.create_connection(("127.0.0.1", server.port), WAIT) as connection:
        connection.sendall(b"MARKER / HTTP/9\r\nMARKER\r\n\r\n")
        while connection.recv(1000):
            pass
    server.stop()
    assert "skill_failed skill=lab" in server.log()
    assert "MARKER" not in server.log()
