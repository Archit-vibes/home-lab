"""Opens Spotify's web page, with a search, on the device that asked (D-082).

Only an ordinary link: no account, no Spotify API, and it cannot start the song.
"""

from __future__ import annotations

import re
from urllib.parse import quote

from core.context import Context
from core.skills.api import PageLink, Reply

HOME = "https://open.spotify.com/"
LABEL = "Open in Spotify"
OPENED = "Here's Spotify."
_AROUND = re.compile(r"^(?:the song\s+|some\s+)|(?:\s+(?:on|in) spotify)?(?:[\s,]+please)?[\s.!?]*$", re.I)


async def play(ctx: Context, text: str) -> Reply:
    song = _AROUND.sub("", text.strip()).strip() or text.strip()
    return Reply(f"Here's {song} on Spotify.", link=PageLink(f"{HOME}search/{quote(song, safe='')}", LABEL))


async def open(ctx: Context) -> Reply:
    return Reply(OPENED, fixed=True, link=PageLink(HOME, LABEL))


async def fixed_lines(ctx: Context) -> list[str]:
    return [OPENED]
