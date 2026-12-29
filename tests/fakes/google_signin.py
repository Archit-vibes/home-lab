"""Sign in against the mock without a browser: `python -m tests.fakes.google_signin` in the test container.

It runs the real sign-in and visits the printed address itself. It refuses to run without the test service.
"""

from __future__ import annotations

import sys
import threading
import urllib.request

from core.config import load_settings
from integrations.google.client import BASE_URL_NAME
from integrations.google.signin import main


def browse(url: str) -> None:
    """Visit the address as a browser would, following the redirect back to the sign-in's listener."""

    def visit() -> None:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url, timeout=30) as response:
            response.read()

    threading.Thread(target=visit, daemon=True).start()


if __name__ == "__main__":
    if not load_settings().secret(BASE_URL_NAME):
        sys.exit(f"{BASE_URL_NAME} is not set: this signs in to the mock Google only.")
    sys.exit(main(browse, name=sys.argv[1] if len(sys.argv) > 1 else ""))
