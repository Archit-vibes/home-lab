"""Authorised calls to Google through `ctx.http`: one refresh and one retry, and failures in plain words."""

from __future__ import annotations

import asyncio
import re
import weakref
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit, urlunsplit

import httpx

from core.config import Settings
from core.context import Clock, HttpClient, ServiceError, ServiceTimeout
from integrations.google import tokens

if TYPE_CHECKING:
    from integrations.google.accounts import Account

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CALENDAR_URL = "https://www.googleapis.com/calendar/v3"
GMAIL_URL = "https://gmail.googleapis.com/gmail/v1/users/me"
BASE_URL_NAME = "JARVIS_GOOGLE_BASE_URL"  # test compose file only (D-041)

SIGN_IN_COMMAND = "python -m integrations.google.signin"
CONTAINER_SIGN_IN_COMMAND = f"docker compose run --rm -p 127.0.0.1:8765:8765 jarvis {SIGN_IN_COMMAND}"
BAD_ANSWER = "Google sent an answer I couldn't read."
# A test service is on this machine or is a compose service (a name without a dot), never an outside host.
_TEST_HOST = re.compile(r"(127\.0\.0\.1|\[::1\]|[a-z][a-z0-9-]*)(:[0-9]{1,5})?")


class GoogleError(Exception):
    """The message is shown and spoken as is. It never holds a token, a secret or outside text."""


class NotSignedIn(GoogleError):
    pass


class SignInFailed(GoogleError):
    pass


class BadAnswer(GoogleError):
    pass


class Refused(GoogleError):
    def __init__(self, status: int) -> None:
        problem = "has a problem right now" if status >= 500 else "refused that request"
        super().__init__(f"Google {problem} (error {status}).")
        self.status = status


class Unreachable(GoogleError):
    """No reply. `sent` is False when the request certainly never arrived."""

    def __init__(self, message: str, *, sent: bool) -> None:
        super().__init__(message)
        self.sent = sent


def in_container() -> bool:
    return Path("/.dockerenv").exists()


def sign_in_command(account: str = "") -> str:
    command = CONTAINER_SIGN_IN_COMMAND if in_container() else SIGN_IN_COMMAND
    return f'{command} "{account}"' if " " in account else f"{command} {account}" if account else command


def google_url(settings: Settings, url: str) -> str:
    """`url`, with the scheme and host of the test service when one is set.

    Anything but a local test service is refused, so that a line in `.env` cannot send the client secret and the
    tokens to another server.
    """
    base = settings.secret(BASE_URL_NAME)
    if not base:
        return url
    other = urlsplit(base)
    if other.scheme not in ("http", "https") or not _TEST_HOST.fullmatch(other.netloc):
        raise SignInFailed(f"{BASE_URL_NAME} is for a local test service only. Remove it from .env.")
    return urlunsplit(urlsplit(url)._replace(scheme=other.scheme, netloc=other.netloc))


def json_object(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except (ValueError, RecursionError) as exc:
        raise BadAnswer(BAD_ANSWER) from exc
    if not isinstance(body, dict):
        raise BadAnswer(BAD_ANSWER)
    return body


async def send(http: HttpClient, method: str, url: str, **kwargs: Any) -> httpx.Response:
    """One request, with every way of getting no reply turned into words."""
    try:
        return await http.request(method, url, **kwargs)
    except ServiceError as exc:
        never_sent = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)
        message = "Google is not responding." if isinstance(exc, ServiceTimeout) else "I couldn't reach Google."
        raise Unreachable(message, sent=not isinstance(exc.__cause__, never_sent)) from exc
    except httpx.HTTPError as exc:  # such as a body that does not decompress
        raise BadAnswer(BAD_ANSWER) from exc


# One refresh at a time, so that several calls that find the token expired ask for one new token.
_locks: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = weakref.WeakKeyDictionary()


def _refresh_lock() -> asyncio.Lock:
    return _locks.setdefault(asyncio.get_running_loop(), asyncio.Lock())


@dataclass(frozen=True)
class Google:
    http: HttpClient
    settings: Settings
    clock: Clock
    account: Account | None = None  # None: the default account

    def __post_init__(self) -> None:
        if self.account is None:  # chosen once, so that one call never crosses accounts
            from integrations.google.accounts import Account, load_blocking

            found = load_blocking(self.settings)
            object.__setattr__(self, "account", found[0] if found else Account())

    @property
    def _account(self) -> Account:
        assert self.account is not None
        return self.account

    @property
    def _name(self) -> str:
        """The account's name, for the sign-in command. The `.env` account needs none while it is the default."""
        account = self._account
        return "" if account.slot == "env" and account.default else account.name

    def signed_in(self) -> None:
        """Raise unless there is a token file to use."""
        self._tokens()

    def _tokens(self) -> tokens.Tokens:
        if not all(self._account.client(self.settings)):
            raise NotSignedIn("Google is not set up yet: add the account again on the Accounts page.")
        found = tokens.load(self.settings.data_dir, self._account.token_file)
        if found is None:
            raise NotSignedIn(f"Google is not signed in yet: run {sign_in_command(self._name)}")
        if (
            found.client_id and found.client_id != self._account.client(self.settings)[0]
        ):  # never another account's sign-in
            raise NotSignedIn(f"Sign in to Google again: run {sign_in_command(self._name)}")
        return found

    async def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        """An authorised request. A token that is refused is replaced once and the request made once more."""
        token = await self._access_token(stale=None)
        response = await self._send(method, url, token, **kwargs)
        if response.status_code != 401:
            return response
        token = await self._access_token(stale=token)
        response = await self._send(method, url, token, **kwargs)
        if response.status_code == 401:
            raise SignInFailed(f"Google sign-in failed. To sign in again, run {sign_in_command(self._name)}")
        return response

    async def get_json(self, url: str, **kwargs: Any) -> dict[str, Any]:
        response = await self.request("GET", url, **kwargs)
        if response.status_code != 200:
            raise Refused(response.status_code)
        return json_object(response)

    async def _send(self, method: str, url: str, token: str, **kwargs: Any) -> httpx.Response:
        headers = {"Authorization": f"Bearer {token}"}
        return await send(self.http, method, google_url(self.settings, url), headers=headers, **kwargs)

    async def _access_token(self, stale: str | None) -> str:
        """A token that has not expired and is not `stale`."""
        async with _refresh_lock():
            current = self._tokens()
            if current.access_token != stale and not current.expired(self.clock.utcnow()):
                return current.access_token
            return (await self._refresh(current)).access_token

    async def _refresh(self, current: tokens.Tokens) -> tokens.Tokens:
        try:
            body = await self.token_request(grant_type="refresh_token", refresh_token=current.refresh_token)
        except Unreachable as exc:  # the request this was for has not been made
            raise Unreachable(str(exc), sent=False) from exc
        except BadAnswer as exc:
            raise SignInFailed(BAD_ANSWER) from exc
        new = tokens.Tokens(
            access_token=body["access_token"],
            refresh_token=body.get("refresh_token") or current.refresh_token,
            expires_at=tokens.expiry(self.clock.utcnow(), body["expires_in"]),
            client_id=self._account.client(self.settings)[0],
            email=current.email,
        )
        try:
            tokens.save(self.settings.data_dir, new, self._account.token_file)
        except OSError as exc:
            raise SignInFailed("I couldn't save the Google sign-in.") from exc
        return new

    async def token_request(self, **form: str) -> dict[str, Any]:
        """The token endpoint. The reply is checked to hold `access_token` and `expires_in`."""
        form["client_id"], form["client_secret"] = self._account.client(self.settings)
        response = await send(self.http, "POST", google_url(self.settings, TOKEN_URL), data=form)
        if response.status_code >= 500:
            raise Refused(response.status_code)
        body = json_object(response)
        if response.status_code != 200:
            error = body.get("error")
            if error == "invalid_grant":
                raise NotSignedIn(f"Sign in to Google again: run {sign_in_command(self._name)}")
            if error == "invalid_client":
                where = " in .env" if self._account.slot == "env" else " on the Accounts page"
                raise SignInFailed(f"Google sign-in failed: check the Google client ID and secret{where}.")
            raise SignInFailed(f"Google sign-in failed (error {response.status_code}).")
        if not isinstance(body.get("access_token"), str) or not body["access_token"]:
            raise BadAnswer(BAD_ANSWER)
        if type(body.get("expires_in")) is not int or not 0 < body["expires_in"] <= 10**7:
            raise BadAnswer(BAD_ANSWER)
        if not isinstance(body.get("refresh_token", ""), str):
            raise BadAnswer(BAD_ANSWER)
        return body
