"""The `models` run collects every test file, so the image needs whatever they read while being imported."""

from __future__ import annotations

from scripts import test_models


def test_the_model_run_can_read_the_pages_source() -> None:
    run = test_models.commands([])[-1]
    assert f"{test_models.ROOT / 'web/src'}:/app/web/src:ro" in run
