"""Small talk: set lines from the answering personality's file."""

from __future__ import annotations

import random

from core.context import Context
from core.skills.api import Reply

NOTHING_TO_SAY = "I have nothing to say to that yet."


def _one_of(ctx: Context, key: str) -> Reply:
    lines = ctx.personality.replies.get(key)
    return Reply(random.choice(lines) if lines else NOTHING_TO_SAY, fixed=True)


async def how_are_you(ctx: Context) -> Reply:
    return _one_of(ctx, "how are you")


async def monologue(ctx: Context) -> Reply:
    return _one_of(ctx, "tell me a monologue")


async def fixed_lines(ctx: Context) -> list[str]:
    return [NOTHING_TO_SAY]  # the personalities' own replies are made ahead by the voice part
