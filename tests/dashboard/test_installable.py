"""R-110: what a phone needs to install the page, served without a session."""

import json
import re
import struct
from pathlib import Path

from core.config import ROOT
from tests.fakes.app import running

PUBLIC = ROOT / "web" / "public"


def size_of(png: bytes) -> str:
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack(">II", png[16:24])
    return f"{width}x{height}"


def test_the_manifest_and_icons_are_served(tmp_path: Path) -> None:
    with running(tmp_path, web_dir=PUBLIC) as client:
        client.cookies.clear()
        response = client.get("/manifest.webmanifest")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/manifest+json")
        manifest = json.loads(response.text)
        assert (manifest["display"], manifest["start_url"]) == ("standalone", "/")
        assert {icon["sizes"] for icon in manifest["icons"]} == {"192x192", "512x512"}
        for icon in manifest["icons"]:
            served = client.get(icon["src"])
            assert served.status_code == 200
            assert size_of(served.content) == icon["sizes"]
        assert size_of(client.get("/apple-touch-icon.png").content) == "180x180"


def test_the_page_points_at_them() -> None:
    page = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    links = dict(re.findall(r'<link rel="(manifest|apple-touch-icon)" href="/([^"]+)"', page))
    assert set(links) == {"manifest", "apple-touch-icon"}
    assert all((PUBLIC / name).is_file() for name in links.values())
    assert 'name="apple-mobile-web-app-capable" content="yes"' in page
