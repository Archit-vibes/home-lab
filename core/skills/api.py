"""What a skill imports (contracts section 4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fastapi import Request

from core.context import Context
from core.errors import ApiError

__all__ = ["PRIVATE", "ApiError", "Confirmation", "Notice", "PageLink", "Reply", "SkillError", "skill_context"]

PRIVATE = "(private)"  # what history keeps of a private reply that gives no summary


@dataclass(frozen=True)
class PageLink:
    """A web page for the device that asked: it tries to open it, and shows a button for it."""

    url: str  # https only
    label: str


@dataclass(frozen=True)
class Reply:
    text: str
    summary: str | None = None  # what history keeps for a private action
    fixed: bool = False  # a set line: its audio may be cached on disk
    link: PageLink | None = None


@dataclass(frozen=True)
class Confirmation:
    question: str
    args: dict[str, Any]  # replaces the action's arguments on "yes"


@dataclass(frozen=True)
class Notice:
    """Something that has fallen due, pushed to open pages (core/notices.py)."""

    id: int
    due: datetime
    text: str  # shown and spoken as is
    told: bool  # some page has had it


class SkillError(Exception):
    """A failure in plain words: the message is shown and spoken as is."""

    def __init__(self, message: str, summary: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.summary = summary


async def skill_context(request: Request) -> Context:
    """For a skill's own routes, mounted at `/api/skills/<name>`: the context of that skill."""
    name = request.url.path.split("/")[3]
    state = request.app.state
    context: Context = state.skills.context(name, await state.personalities.active())
    return context
