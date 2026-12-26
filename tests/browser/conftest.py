"""A browser, a built page and a fresh server for each test. Everything started here is stopped here."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from collections.abc import Iterator
from contextlib import ExitStack, suppress
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser, Dialog, Playwright, sync_playwright

from core.config import ROOT
from tests.browser.site import OpenPerson, Person, Site

# The installed Edge; "chromium" is Playwright's own download (README.md).
CHANNEL = os.environ.get("JARVIS_TEST_BROWSER") or "msedge"
BUILD_SECONDS = 60
# A folder with the page already built from this source; `scripts/check.py --browser` sets it.
WEB_DIR = "JARVIS_TEST_WEB_DIR"
LAPTOP: dict[str, Any] = {"viewport": {"width": 1366, "height": 768}}


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    here = Path(__file__).parent
    for item in items:
        if here in item.path.parents:
            item.add_marker(pytest.mark.browser)


@pytest.fixture(scope="session")
def playwright() -> Iterator[Playwright]:
    with sync_playwright() as started:
        yield started


@pytest.fixture(scope="session")
def browser(playwright: Playwright) -> Iterator[Browser]:
    with playwright.chromium.launch(channel=CHANNEL) as launched:
        yield launched


def given_web() -> Path | None:
    folder = os.environ.get(WEB_DIR)
    if not folder:
        return None
    assert (Path(folder) / "index.html").is_file(), f"{WEB_DIR}={folder} has no index.html"
    return Path(folder)


@pytest.fixture(scope="session")
def web(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The page built from the current source, apart from `web/dist`, unless one is given. The workers of one run
    share it.

    Vite refuses a second build of the same project, so whoever finds one running (another worker, or a check
    started by hand) waits for it.
    """
    if given := given_web():
        return given
    base = tmp_path_factory.getbasetemp()
    shared = (base.parent if "PYTEST_XDIST_WORKER" in os.environ else base) / "web-dist"
    own = tmp_path_factory.mktemp("web") / "dist"
    npm = shutil.which("npm")
    assert npm, "npm is not installed"
    command = [npm, "run", "build", "--prefix", str(ROOT / "web"), "--", "--outDir", str(own)]
    deadline = time.monotonic() + BUILD_SECONDS
    while not shared.exists():
        built = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", check=False)
        if built.returncode == 0:
            with suppress(FileExistsError):  # another worker was first; its page is the same
                own.rename(shared)
            break
        output = built.stdout + built.stderr
        assert "another Vite build process" in output and time.monotonic() < deadline, output
        time.sleep(0.2)
    return shared


@pytest.fixture
def site(tmp_path: Path, web: Path) -> Iterator[Site]:
    """Not started yet, so that a test can set the clock first."""
    site = Site(tmp_path, web)
    try:
        yield site
    finally:
        site.stop()


@pytest.fixture(params=["iphone", "laptop"])
def size(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def new_person(size: str, site: Site, browser: Browser, playwright: Playwright) -> Iterator[OpenPerson]:
    """Opens the site in another browser window. A script error in any of them fails the test."""
    phone = size == "iphone"
    device = playwright.devices["iPhone 13"] | {"viewport": {"width": 390, "height": 844}} if phone else LAPTOP
    options = {name: value for name, value in device.items() if name != "default_browser_type"}
    errors: list[str] = []

    def refuse_dialog(dialog: Dialog) -> None:
        errors.append(f"dialog: {dialog.message}")
        dialog.dismiss()

    with ExitStack() as opened:

        def open_window() -> Person:
            context = opened.enter_context(browser.new_context(**options, locale="en-IN", timezone_id="Asia/Kolkata"))
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("dialog", refuse_dialog)
            return Person(page, site, phone=phone)

        yield open_window
    assert not errors


@pytest.fixture
def person(site: Site, new_person: OpenPerson) -> Person:
    """The site is running and its page is open and connected."""
    site.start()
    person = new_person()
    person.open()
    person.connected()
    return person
