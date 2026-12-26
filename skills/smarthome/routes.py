"""`/api/skills/smarthome`: linked devices with their state, and what Home Assistant offers (contracts section 7)."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from core.context import Context
from core.skills.api import ApiError, skill_context
from integrations.homeassistant import Entity, HomeAssistant, HomeAssistantError, NotResponding, Offline

from .devices import NAME_CHARS, HA_ENV, Device, client, linked, name_key, url_problem

router = APIRouter()


class NewDevice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str
    entity_id: str


def _home(ctx: Context = Depends(skill_context)) -> HomeAssistant:
    if ctx.settings.secret(HA_ENV) is None:
        raise ApiError("unavailable", f"smarthome is not set up yet: {HA_ENV} missing.")
    if reason := url_problem(ctx.config.get("url")):
        raise ApiError("unavailable", f"smarthome is not set up: {reason}")
    return client(ctx)


def _unavailable(ctx: Context, error: HomeAssistantError) -> ApiError:
    ctx.log.warning("home_assistant_failed", code=error.code)
    return ApiError("unavailable", error.message)


def _state(device: Device, entities: dict[str, Entity], silent: set[str]) -> str:
    entity = entities.get(device.entity_id)
    if entity is None or device.entity_id in silent or entity.state not in ("on", "off"):
        return "offline"
    return entity.state


@router.get("/devices")
async def devices(ctx: Context = Depends(skill_context)) -> dict[str, list[dict[str, object]]]:
    """With Home Assistant down the names are still listed, all offline, so that they can be removed."""
    found = await linked(ctx)
    entities: dict[str, Entity] = {}
    silent: set[str] = set()
    if found:
        home = _home(ctx)
        try:
            entities, silent = await home.fresh(device.entity_id for device in found)
        except (Offline, NotResponding) as error:
            ctx.log.warning("home_assistant_failed", code=error.code)
        except HomeAssistantError as error:
            raise _unavailable(ctx, error) from error
    items = [
        {"id": d.id, "name": d.name, "entity_id": d.entity_id, "state": _state(d, entities, silent)} for d in found
    ]
    return {"items": items}


async def _offered(ctx: Context, home: HomeAssistant) -> dict[str, Entity]:
    try:
        return await home.entities()
    except HomeAssistantError as error:
        raise _unavailable(ctx, error) from error


@router.get("/entities")
async def entities(
    ctx: Context = Depends(skill_context), home: HomeAssistant = Depends(_home)
) -> dict[str, list[dict[str, str]]]:
    found = sorted((await _offered(ctx, home)).values(), key=lambda e: (e.friendly_name.casefold(), e.entity_id))
    return {"items": [{"entity_id": e.entity_id, "friendly_name": e.friendly_name} for e in found]}


@router.post("/devices")
async def add(
    new: NewDevice, ctx: Context = Depends(skill_context), home: HomeAssistant = Depends(_home)
) -> dict[str, object]:
    name = " ".join(new.name.split())
    key = name_key(name)
    if not key:
        raise ApiError("bad_request", "Give the device a name.")
    if len(name) > NAME_CHARS:
        raise ApiError("bad_request", f"The name is over {NAME_CHARS} characters.")
    if new.entity_id not in await _offered(ctx, home):
        raise ApiError("bad_request", "Home Assistant has no such light, switch or fan.")
    try:
        row_id = await ctx.db.execute(
            "INSERT INTO devices (name, name_key, home_assistant_id) VALUES (?, ?, ?)", (name, key, new.entity_id)
        )
    except sqlite3.IntegrityError as exc:
        raise ApiError("conflict", "Another device already has that name.") from exc
    return {"item": {"id": row_id, "name": name, "entity_id": new.entity_id}}


@router.delete("/devices/{device_id}")
async def remove(device_id: int, ctx: Context = Depends(skill_context)) -> dict[str, bool]:
    async with ctx.db.transaction() as tx:
        if not -(2**63) <= device_id < 2**63 or not await tx.fetch_one(
            "SELECT 1 FROM devices WHERE id = ?", (device_id,)
        ):
            raise ApiError("not_found", "There is no such device.")
        await tx.execute("DELETE FROM devices WHERE id = ?", (device_id,))
    return {"deleted": True}
