"""A mock Google for tests: the parts of OAuth, Calendar v3 and Gmail v1 that Jarvis uses. Standard library only.

Request and reply shapes follow Google's reference pages (read 2026-12-27). Google does not document the token
endpoint's error bodies (these follow RFC 6749 section 5.2) or the wording of the gmail.metadata refusals.

In a test: `with MockGoogle() as google:` and change `google.state` or call `google.fault(...)`.
In compose.test.yaml: `python /fakes/google_server.py --host 0.0.0.0 --port 8080 --seed`; control it with
`POST /_mock` and read `GET /_mock`.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import secrets
import threading
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Self
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

CLIENT_ID = "example-client-id"
CLIENT_SECRET = "example-client-secret"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"
MAIL_SCOPE = "https://www.googleapis.com/auth/gmail.metadata"
ZONE = timezone(timedelta(hours=5, minutes=30))  # the calendar's own zone: Asia/Kolkata
EVENT_ID = re.compile(r"[a-v0-9]{5,1024}")

# What a fault does to a request whose "METHOD /path" holds its text.
FAULTS = ("500", "html", "empty", "forbidden", "gone", "slow", "drop", "half", "lost_reply")


@dataclass
class Fault:
    match: str
    kind: str
    times: int | None = None  # None: until cleared
    seconds: float = 30  # for "slow"


@dataclass
class State:
    client_id: str = CLIENT_ID
    client_secret: str = CLIENT_SECRET
    expires_in: int = 3599
    grant: tuple[str, ...] = (CALENDAR_SCOPE, MAIL_SCOPE)  # what consent gives
    deny: bool = False
    codes: dict[str, dict[str, str]] = field(default_factory=dict)
    access: set[str] = field(default_factory=set)
    refresh: set[str] = field(default_factory=set)
    events: dict[str, dict[str, dict[str, Any]]] = field(default_factory=lambda: {"primary": {}})
    mails: list[dict[str, Any]] = field(default_factory=list)
    faults: list[Fault] = field(default_factory=list)
    log: list[tuple[str, str, dict[str, list[str]]]] = field(default_factory=list)  # method, path, query
    email: str = "home@example.com"
    others: dict[str, State] = field(default_factory=dict)  # further accounts, by client id

    def add_account(self, client_id: str, email: str) -> State:
        """Another Google account behind its own client: its own tokens, events and mail."""
        other = self.others[client_id] = State(client_id=client_id, email=email)
        return other

    def for_client(self, client_id: str | None) -> State:
        return self.others.get(client_id or "", self)

    def for_token(self, token: str) -> State:
        return next((other for other in self.others.values() if token in other.access), self)

    def issue(self) -> tuple[str, str]:
        """A fresh access token and refresh token."""
        access, refresh = f"access-{secrets.token_hex(8)}", f"refresh-{secrets.token_hex(8)}"
        self.access.add(access)
        self.refresh.add(refresh)
        return access, refresh

    def expire(self) -> None:
        """Every access token stops working; refresh tokens still do."""
        self.access.clear()

    def revoke(self) -> None:
        self.access.clear()
        self.refresh.clear()

    def add_event(self, title: str | None, start: str, end: str | None = None, **more: Any) -> str:
        """`start` is a date (all day) or a date-time with offset. `end` defaults to one day or one hour."""
        identifier = more.pop("id", None) or secrets.token_hex(16)
        event: dict[str, Any] = {"id": identifier, "status": "confirmed", **more}
        if title is not None:
            event["summary"] = title
        if len(start) == 10:
            event["start"] = {"date": start}
            event["end"] = {"date": end or str(date.fromisoformat(start) + timedelta(days=1))}
        else:
            event["start"] = {"dateTime": start}
            event["end"] = {"dateTime": end or (datetime.fromisoformat(start) + timedelta(hours=1)).isoformat()}
        self.events["primary"][identifier] = event
        return str(identifier)

    def add_mail(
        self, sender: str | None, subject: str | None, *, received_ms: int | None = None, unread: bool = True
    ) -> str:
        number = len(self.mails) + 1
        headers = [{"name": name, "value": value} for name, value in (("From", sender), ("Subject", subject)) if value]
        identifier = f"m{number:04}"
        self.mails.append(
            {
                "id": identifier,
                "threadId": identifier,
                "labelIds": ["INBOX", "UNREAD"] if unread else ["INBOX"],
                "snippet": "BODY-TEXT-THAT-IS-NEVER-READ",
                "internalDate": str(received_ms if received_ms is not None else 1_700_000_000_000 + number),
                "payload": {"headers": headers},
            }
        )
        return identifier


def seed(state: State) -> None:
    """A little data around the real today, for trying the running site."""
    today = datetime.now(ZONE).date()
    state.add_event("Holiday", str(today))
    state.add_event("Standup", f"{today}T23:30:00+05:30")
    state.add_event("Review", f"{today + timedelta(days=1)}T11:00:00+05:30")
    for number in range(1, 8):
        state.add_mail(f"Sender {number} <s{number}@example.com>", f"Subject {number}")


def _bounds(event: dict[str, Any]) -> tuple[datetime, datetime]:
    def moment(value: dict[str, str]) -> datetime:
        if "date" in value:
            return datetime.fromisoformat(value["date"]).replace(tzinfo=ZONE)
        found = datetime.fromisoformat(value["dateTime"])
        return found if found.tzinfo else found.replace(tzinfo=ZONE)

    return moment(event["start"]), moment(event["end"])


def _received(mail: dict[str, Any]) -> int:
    value = str(mail.get("internalDate", ""))
    return int(value) if value.isdigit() else 0


class Reject(Exception):
    def __init__(self, status: int, reason: str, message: str) -> None:
        error = {"domain": "global", "reason": reason, "message": message}
        self.status = status
        self.body = {"error": {"errors": [error], "code": status, "message": message}}


class _Handler(BaseHTTPRequestHandler):
    server: _Server
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        self._serve()

    def do_POST(self) -> None:
        self._serve()

    def do_PUT(self) -> None:
        self._serve()

    def do_PATCH(self) -> None:
        self._serve()

    def do_DELETE(self) -> None:
        self._serve()

    def log_message(self, format: str, *args: object) -> None:
        pass

    def _serve(self) -> None:
        self.close_connection = True
        parts = urlsplit(self.path)
        path, query = parts.path, parse_qs(parts.query)
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        state = self.server.state
        if path == "/_mock":
            self._control(raw)
            return
        with self.server.lock:
            state.log.append((self.command, path, query))
            fault = self._fault(f"{self.command} {path}")
        kind = fault.kind if fault else None
        if kind == "slow":
            assert fault is not None
            if self.server.released.wait(fault.seconds):
                return
        if kind == "drop":
            return
        if kind == "500":
            self._json(500, Reject(500, "backendError", "Backend Error").body)
            return
        if kind == "forbidden":
            self._json(403, Reject(403, "forbidden", "Forbidden").body)
            return
        if kind == "gone":
            self._json(404, Reject(404, "notFound", "Requested entity was not found.").body)
            return
        if kind == "html":
            self._send(200, b"<html><body>Sign in to this network</body></html>", "text/html")
            return
        if kind == "empty":
            self._json(200, {})
            return
        try:
            with self.server.lock:
                status, body = self._route(path, query, raw)
        except Reject as refused:
            status, body = refused.status, refused.body
        except (ValueError, KeyError, TypeError):
            status, body = 400, Reject(400, "badRequest", "Bad Request").body
        if kind == "lost_reply":  # done, and the reply never arrives
            return
        if status == 302:
            self.send_response(302)
            self.send_header("Location", body["location"])
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        data = b"" if status == 204 else json.dumps(body).encode()
        self._send(status, data[: len(data) // 2] if kind == "half" else data, length=len(data))

    def _fault(self, request: str) -> Fault | None:
        for fault in self.server.state.faults:
            if fault.match in request and fault.times != 0:
                if fault.times is not None:
                    fault.times -= 1
                return fault
        return None

    def _send(self, status: int, data: bytes, kind: str = "application/json", length: int | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data) if length is None else length))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status: int, body: Any) -> None:
        self._send(status, json.dumps(body).encode())

    def _route(self, path: str, query: dict[str, list[str]], raw: bytes) -> tuple[int, Any]:
        if path == "/o/oauth2/v2/auth" and self.command == "GET":
            return self._authorise({key: values[0] for key, values in query.items()})
        if path == "/token" and self.command == "POST":
            return self._token({key: values[0] for key, values in parse_qs(raw.decode()).items()})
        if path.startswith("/calendar/v3/calendars/"):
            self._signed_in()
            calendar, _, rest = path.removeprefix("/calendar/v3/calendars/").partition("/")
            return self._calendar(unquote(calendar), rest, query, raw)
        if path.startswith("/gmail/v1/users/me/"):
            self._signed_in()
            return self._gmail(path.removeprefix("/gmail/v1/users/me/"), query)
        raise Reject(404, "notFound", "Not Found")

    def _authorise(self, asked: dict[str, str]) -> tuple[int, Any]:
        redirect = asked.get("redirect_uri", "")
        if (
            asked.get("client_id") != self.server.state.for_client(asked.get("client_id")).client_id
            or urlsplit(redirect).hostname != "127.0.0.1"
            or asked.get("response_type") != "code"
            or asked.get("code_challenge_method") != "S256"
            or not asked.get("code_challenge")
            or not set(asked.get("scope", "").split()) <= {CALENDAR_SCOPE, MAIL_SCOPE}
        ):
            raise Reject(400, "badRequest", "invalid_request")
        state = self.server.state.for_client(asked.get("client_id"))
        if state.deny:
            answer = {"error": "access_denied", "state": asked.get("state", "")}
        else:
            code = secrets.token_urlsafe(16)
            state.codes[code] = asked
            answer = {"code": code, "state": asked.get("state", "")}
        return 302, {"location": f"{redirect}?{urlencode(answer)}"}

    def _token(self, form: dict[str, str]) -> tuple[int, Any]:
        state = self.server.state.for_client(form.get("client_id"))
        if form.get("client_id") != state.client_id or form.get("client_secret") != state.client_secret:
            return 401, {"error": "invalid_client", "error_description": "Unauthorized"}
        invalid = 400, {"error": "invalid_grant", "error_description": "Token has been expired or revoked."}
        reply: dict[str, Any] = {"expires_in": state.expires_in, "token_type": "Bearer"}
        if form.get("grant_type") == "refresh_token":
            if form.get("refresh_token") not in state.refresh:
                return invalid
            access, unused = state.issue()
            state.refresh.discard(unused)
        elif form.get("grant_type") == "authorization_code":
            asked = state.codes.pop(form.get("code", ""), None)  # a code works once
            digest = hashlib.sha256(form.get("code_verifier", "").encode()).digest()
            challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
            if not asked or asked["code_challenge"] != challenge or asked["redirect_uri"] != form.get("redirect_uri"):
                return invalid
            access, refresh = state.issue()
            reply["refresh_token"] = refresh
        else:
            return 400, {"error": "unsupported_grant_type"}
        return 200, {"access_token": access, "scope": " ".join(state.grant), **reply}

    def state_of_token(self) -> State:
        return self.server.state.for_token(self.headers.get("Authorization", "").removeprefix("Bearer "))

    def _signed_in(self) -> None:
        token = self.headers.get("Authorization", "").removeprefix("Bearer ")
        if token not in self.state_of_token().access:
            raise Reject(401, "authError", "Invalid Credentials")

    def _calendar(self, calendar: str, rest: str, query: dict[str, list[str]], raw: bytes) -> tuple[int, Any]:
        events = self.state_of_token().events.get(calendar)
        collection, _, identifier = rest.partition("/")
        if events is None or collection != "events":
            raise Reject(404, "notFound", "Not Found")
        if identifier:
            if self.command not in ("GET", "DELETE"):
                raise Reject(403, "forbidden", "The mock does not change events.")
            if identifier not in events:
                raise Reject(404, "notFound", "Not Found")
            if self.command == "DELETE":
                if events[identifier]["status"] == "cancelled":
                    raise Reject(410, "deleted", "Resource has been deleted")
                events[identifier]["status"] = "cancelled"
                return 204, None
            return 200, events[identifier]
        if self.command == "POST":
            return self._insert(events, json.loads(raw))
        if self.command != "GET":
            raise Reject(404, "notFound", "Not Found")
        return self._list(events, {key: values[0] for key, values in query.items()})

    def _insert(self, events: dict[str, dict[str, Any]], body: dict[str, Any]) -> tuple[int, Any]:
        identifier = body.get("id") or secrets.token_hex(16)
        if not isinstance(identifier, str) or not EVENT_ID.fullmatch(identifier):
            raise Reject(400, "invalid", "Invalid resource id value.")
        start, end = _bounds(body)  # KeyError without start and end
        if end < start:
            raise Reject(400, "invalid", "The specified time range is empty.")
        if identifier in events:  # also when that one was deleted
            raise Reject(409, "duplicate", "The requested identifier already exists.")
        events[identifier] = {**body, "id": identifier, "status": "confirmed"}
        return 200, events[identifier]

    def _list(self, events: dict[str, dict[str, Any]], asked: dict[str, str]) -> tuple[int, Any]:
        if asked.get("orderBy") == "startTime" and asked.get("singleEvents") != "true":
            raise Reject(400, "invalid", "The requested ordering is not available for the particular query.")
        low, high = asked.get("timeMin"), asked.get("timeMax")
        found = []
        for event in events.values():
            start, end = _bounds(event)
            # timeMin bounds the end and timeMax the start, both exclusive.
            if event["status"] == "cancelled" or (low and end <= datetime.fromisoformat(low)):
                continue
            if high and start >= datetime.fromisoformat(high):
                continue
            found.append(event)
        found.sort(key=lambda event: _bounds(event)[0])
        first, size = int(asked.get("pageToken", 0)), int(asked.get("maxResults", 250))
        body: dict[str, Any] = {"kind": "calendar#events", "items": found[first : first + size]}
        if first + size < len(found):
            body["nextPageToken"] = str(first + size)
        return 200, body

    def _gmail(self, rest: str, query: dict[str, list[str]]) -> tuple[int, Any]:
        if self.command != "GET":
            raise Reject(403, "insufficientPermissions", "Request had insufficient authentication scopes.")
        mails = self.state_of_token().mails
        if rest == "profile":
            return 200, {"emailAddress": self.state_of_token().email}
        if rest.startswith("labels/"):
            label = rest.removeprefix("labels/")
            having = [mail for mail in mails if label in mail["labelIds"]]
            unread = sum("UNREAD" in mail["labelIds"] for mail in having)
            return 200, {"id": label, "name": label, "messagesTotal": len(having), "messagesUnread": unread}
        if rest == "messages":
            if "q" in query:
                raise Reject(403, "forbidden", "Metadata scope does not support 'q' parameter")
            wanted = set(query.get("labelIds", []))
            found = [mail for mail in mails if wanted <= set(mail["labelIds"])]
            found.sort(key=_received, reverse=True)
            size = int(query.get("maxResults", ["100"])[0])
            body: dict[str, Any] = {"resultSizeEstimate": len(found)}
            if found:
                body["messages"] = [{"id": mail["id"], "threadId": mail["threadId"]} for mail in found[:size]]
            return 200, body
        identifier = unquote(rest.removeprefix("messages/"))
        match = [mail for mail in mails if mail["id"] == identifier]
        if not rest.startswith("messages/") or not match:
            raise Reject(404, "notFound", "Requested entity was not found.")
        form = query.get("format", ["full"])[0]
        if form not in ("metadata", "minimal"):
            raise Reject(403, "forbidden", f"Metadata scope doesn't allow format {form.upper()}")
        mail = {key: value for key, value in match[0].items() if key != "payload"}
        if form == "metadata":
            names = {name.casefold() for name in query.get("metadataHeaders", [])}
            headers = match[0]["payload"]["headers"]
            mail["payload"] = {
                "headers": [
                    h for h in headers if not names or (isinstance(h, dict) and str(h.get("name")).casefold() in names)
                ]
            }
        return 200, mail

    def _control(self, raw: bytes) -> None:
        """Only the mock has this. `{"reset": true, "expire": true, "revoke": true, "fault": {...},
        "event": {...}, "mail": {...}}`, any of them. GET gives the requests seen and the events held."""
        state = self.server.state
        with self.server.lock:
            if self.command == "POST":
                asked = json.loads(raw)
                if asked.get("reset"):
                    state.faults.clear()
                    state.log.clear()
                    state.mails.clear()
                    state.events = {"primary": {}}
                if asked.get("expire"):
                    state.expire()
                if asked.get("revoke"):
                    state.revoke()
                if "fault" in asked:
                    state.faults.append(Fault(**asked["fault"]))
                if "event" in asked:
                    state.add_event(**asked["event"])
                if "mail" in asked:
                    state.add_mail(**asked["mail"])
            requests = [{"method": method, "path": path, "query": query} for method, path, query in state.log]
            self._json(200, {"requests": requests, "events": list(state.events["primary"].values())})


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], state: State) -> None:
        self.state = state
        self.lock = threading.Lock()
        self.released = threading.Event()  # ends the slow answers
        super().__init__(address, _Handler)

    def handle_error(self, request: object, client_address: object) -> None:
        pass  # a client that gave up on a slow or half reply


class MockGoogle:
    """The mock on a free port of this machine, for one test."""

    def __init__(self, state: State | None = None) -> None:
        self.state = state or State()
        self._server = _Server(("127.0.0.1", 0), self.state)
        self._thread = threading.Thread(target=self._server.serve_forever, args=(0.02,), daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def fault(self, match: str, kind: str, times: int | None = None, seconds: float = 30) -> None:
        assert kind in FAULTS
        self.state.faults.append(Fault(match, kind, times, seconds))

    def requests(self, path: str = "") -> list[tuple[str, str, dict[str, list[str]]]]:
        return [entry for entry in self.state.log if path in entry[1]]

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._server.released.set()
        self._server.shutdown()
        self._server.server_close()
        self._thread.join()


def main() -> None:
    parser = argparse.ArgumentParser(description="A mock Google, for tests only.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--seed", action="store_true", help="hold a few events and mails")
    args = parser.parse_args()
    state = State()
    if args.seed:
        seed(state)
    _Server((args.host, args.port), state).serve_forever()


if __name__ == "__main__":
    main()
