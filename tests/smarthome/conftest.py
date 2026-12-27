from __future__ import annotations

from collections.abc import Iterator

import pytest

from tests.fakes.homeassistant import FakeHomeAssistant, fake_home_assistant


@pytest.fixture
def home() -> Iterator[FakeHomeAssistant]:
    """A desk light, a fan plug and a test fan (a test entity, not a real device)."""
    with fake_home_assistant() as fake:
        fake.add("light.wiz_light", name="WiZ light")
        fake.add("switch.wiz_plug", name="WiZ plug")
        fake.add("fan.test_fan", name="Test fan")
        fake.polled |= {"light.wiz_light", "switch.wiz_plug"}
        yield fake
