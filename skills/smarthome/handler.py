"""Smart home: turn a linked device on or off and say its state. "Done" is said only after reading it back."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Any

from core.context import Context
from core.skills.api import SkillError
from integrations.homeassistant import Entity, HomeAssistant, HomeAssistantError, NotResponding

from .devices import Device, client, closest, linked, meant, name_key, url_problem

READ_BACK_S = 3.0  # how long a switched device may take to report it (contracts section 14)
READ_EVERY_S = 0.25


def check_config(config: Mapping[str, Any]) -> str | None:
    url = config.get("url")
    return None if url in (None, "") else url_problem(url)  # a missing url is answered through `requires`


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:]


async def _device(ctx: Context, name: str) -> Device:
    """The device with this name, or the only one clearly meant by it (D-037, D-075); else nothing is switched."""
    devices = await linked(ctx)
    key = name_key(name)
    for device in devices:
        if device.name_key == key:
            return device
    if found := meant(key, devices):
        return found
    nearest = closest(key, devices)
    if nearest is None:
        raise SkillError("No devices are linked yet. Add one on the Devices screen.")
    raise SkillError(f"I have no device called {name}. The closest is {nearest.name}.")


def _present(entities: Mapping[str, Entity], device: Device) -> str:
    """The state of a device that can be reached."""
    entity = entities.get(device.entity_id)
    if entity is None:
        raise SkillError(_sentence(f"{device.name} is no longer in Home Assistant."))
    if entity.state == "unavailable":
        raise SkillError(_sentence(f"{device.name} is offline."))
    return entity.state


def _failed(ctx: Context, error: HomeAssistantError, device: Device, asked: str) -> SkillError:
    """A failure after Home Assistant has just answered, so a silence is the device's."""
    ctx.log.warning("home_assistant_failed", code=error.code)
    if isinstance(error, NotResponding):
        return SkillError(_sentence(f"{device.name} is not responding."))
    if error.code == "refused":
        return SkillError(f"Home Assistant could not {asked} {device.name}. Check that it is online.")
    return SkillError(error.message)


async def _read(ctx: Context, home: HomeAssistant) -> dict[str, Entity]:
    try:
        return await home.entities()
    except HomeAssistantError as error:
        ctx.log.warning("home_assistant_failed", code=error.code)
        raise SkillError(error.message) from error


async def _turn(ctx: Context, name: str, on: bool) -> str:
    device = await _device(ctx, name)
    home = client(ctx)
    _present(await _read(ctx, home), device)
    wanted = "on" if on else "off"
    try:
        await home.turn(device.entity_id, on)
    except HomeAssistantError as error:
        raise _failed(ctx, error, device, f"turn {wanted}") from error
    loop = asyncio.get_running_loop()
    until = loop.time() + READ_BACK_S
    while True:
        state = _present(await _read(ctx, home), device)
        if state == wanted:
            return _sentence(f"{device.name} is {wanted}.")
        if loop.time() >= until:
            raise SkillError(f"I asked, but {device.name} still reads {state}.")
        await asyncio.sleep(READ_EVERY_S)


async def hint_words(ctx: Context) -> list[str]:
    return [device.name for device in await linked(ctx)]


async def turn_on(ctx: Context, name: str) -> str:
    return await _turn(ctx, name, True)


async def turn_off(ctx: Context, name: str) -> str:
    return await _turn(ctx, name, False)


async def status(ctx: Context, name: str) -> str:
    device = await _device(ctx, name)
    home = client(ctx)
    _present(await _read(ctx, home), device)
    try:
        entities, silent = await home.fresh([device.entity_id])
    except HomeAssistantError as error:
        ctx.log.warning("home_assistant_failed", code=error.code)
        raise SkillError(error.message) from error
    state = _present(entities, device)
    if device.entity_id in silent:
        raise SkillError(_sentence(f"{device.name} is not responding."))
    if state not in ("on", "off"):
        raise SkillError(f"I don't know whether {device.name} is on.")
    return _sentence(f"{device.name} is {state}.")
