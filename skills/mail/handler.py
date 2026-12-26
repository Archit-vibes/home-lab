"""Mail: the senders and subjects of the newest unread messages in the inbox. Read only."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from core.context import Context
from core.skills.api import Reply, SkillError
from integrations.google import one_line
from integrations.google.client import Google, GoogleError
from integrations.google.mail import unread as read_unread

DEFAULT_LISTED = 5
MAX_LISTED = 20
SUMMARY = "Read unread mail."


def check_config(config: Mapping[str, Any]) -> str | None:
    count = config.get("max_listed", DEFAULT_LISTED)
    if type(count) is int and 0 < count <= MAX_LISTED:
        return None
    return f"max_listed must be a whole number from 1 to {MAX_LISTED}."


async def unread(ctx: Context) -> Reply:
    google = Google(ctx.http, ctx.settings, ctx.clock)
    try:
        found = await read_unread(google, ctx.config.get("max_listed", DEFAULT_LISTED))
    except GoogleError as exc:
        ctx.log.warning("google_failed", skill="mail", error_type=type(exc).__name__)
        raise SkillError(str(exc), summary=SUMMARY) from exc
    if not found.total and not found.newest:
        return Reply("You have no unread mail in your inbox.", summary=SUMMARY)
    total = max(found.total, len(found.newest))
    heading = f"You have {total} unread {'email' if total == 1 else 'emails'} in your inbox."
    if total > len(found.newest) > 0:
        heading += f" The newest {len(found.newest)} are:"
    lines = [
        f"From {one_line(mail.sender, 80) or 'an unknown sender'}: {one_line(mail.subject) or '(no subject)'}"
        for mail in found.newest
    ]
    return Reply("\n".join([heading, *lines]), summary=SUMMARY)
