"""Gmail, read only, under the `gmail.metadata` scope: no search query and no message bodies (D-020)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from email.errors import MessageError
from email.header import decode_header, make_header
from email.utils import parseaddr
from typing import Any
from urllib.parse import quote

from integrations.google.client import BAD_ANSWER, GMAIL_URL, BadAnswer, Google, Refused


@dataclass(frozen=True)
class Mail:
    sender: str  # empty when unknown
    subject: str  # empty when there is none
    received_ms: int


@dataclass(frozen=True)
class Unread:
    total: int  # unread messages in the inbox
    newest: list[Mail]  # newest first


def _decoded(value: str) -> str:
    """RFC 2047 words such as `=?utf-8?q?...?=` as text; anything else unchanged."""
    try:
        return str(make_header(decode_header(value)))
    except (ValueError, LookupError, MessageError):  # any sender can write a broken one
        return value


def _sender(value: str) -> str:
    name, address = parseaddr(value)
    return _decoded(name) or address or value


def _mail(body: dict[str, Any]) -> Mail:
    payload = body.get("payload")
    headers = payload.get("headers") if isinstance(payload, dict) else None
    found: dict[str, str] = {}
    for header in headers if isinstance(headers, list) else []:
        if isinstance(header, dict):
            name, value = header.get("name"), header.get("value")
            if isinstance(name, str) and isinstance(value, str):
                found.setdefault(name.casefold(), value)
    try:
        received = int(body.get("internalDate", 0))
    except (TypeError, ValueError, OverflowError):
        received = 0
    return Mail(_sender(found.get("from", "")), _decoded(found.get("subject", "")), received)


async def _message(google: Google, identifier: str) -> Mail | None:
    params = [("format", "metadata"), ("metadataHeaders", "From"), ("metadataHeaders", "Subject")]
    try:
        body = await google.get_json(f"{GMAIL_URL}/messages/{quote(identifier, safe='')}", params=params)
    except Refused as exc:
        if exc.status == 404:  # deleted since it was listed
            return None
        raise
    if body.get("id") != identifier:
        raise BadAnswer(BAD_ANSWER)
    return _mail(body)


async def unread(google: Google, limit: int) -> Unread:
    label = await google.get_json(f"{GMAIL_URL}/labels/INBOX")
    total = label.get("messagesUnread")
    if type(total) is not int or total < 0:
        raise BadAnswer(BAD_ANSWER)
    params = [("labelIds", "INBOX"), ("labelIds", "UNREAD"), ("maxResults", str(limit))]
    listed = await google.get_json(f"{GMAIL_URL}/messages", params=params)
    items = listed.get("messages", [])  # Gmail leaves the key out when there are none
    if not isinstance(items, list):
        raise BadAnswer(BAD_ANSWER)
    identifiers = [item.get("id") if isinstance(item, dict) else None for item in items[:limit]]
    if not all(isinstance(identifier, str) and identifier for identifier in identifiers):
        raise BadAnswer(BAD_ANSWER)
    # Together, so that a slow service costs one timeout and not one per message.
    found = await asyncio.gather(*(_message(google, str(identifier)) for identifier in identifiers))
    newest = sorted((mail for mail in found if mail), key=lambda mail: mail.received_ms, reverse=True)
    return Unread(total, newest)
