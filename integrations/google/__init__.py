"""Google Calendar and Gmail over REST (contracts section 11). Outside text is only ever data."""


def one_line(text: str, limit: int = 200) -> str:
    """A title, subject or sender as one bounded line, so that it cannot pose as further lines of a reply."""
    line = " ".join(text.split())
    return line if len(line) <= limit else line[: limit - 1].rstrip() + "\u2026"
