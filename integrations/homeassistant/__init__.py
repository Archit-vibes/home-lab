"""Home Assistant's REST API (contracts sections 11 and 14): read states, switch a light, switch or fan, refresh.

One try per call: no retry, so a wrong token is not tried again and again (R-129).

`homeassistant.update_entity` on a WiZ device answers at once: Home Assistant asks the device 0.35 s later and gives
up after 13 s (seen, 2026.12.3). So a fresh state is one reported again after that call, and a device that does not
report again is silent.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import httpx

from core.context import HttpClient, ServiceOffline, ServiceTimeout

DOMAINS = ("light", "switch", "fan")
_ENTITY_ID = re.compile(rf"(?:{'|'.join(DOMAINS)})\.[a-z0-9_]+")  # also keeps the id safe to put in a path
NAME_CHARS = 100  # a friendly name is outside text: cut, never trusted to be short
ASK_S = 3.0  # how long a device may take to report after being asked
READ_EVERY_S = 0.25
# The integration whose entities report again when a poll asked for by update_entity comes back.
_POLLED = "{{ integration_entities('wiz') | to_json }}"


class HomeAssistantError(Exception):
    """A failed call. The message is in plain words and can be shown and spoken."""

    message = "Home Assistant could not do that."
    code = "refused"

    def __init__(self) -> None:
        super().__init__(self.message)


class Offline(HomeAssistantError):
    message = "Home Assistant is offline."
    code = "offline"


class NotResponding(HomeAssistantError):
    message = "Home Assistant is not responding."
    code = "not_responding"


class SignInFailed(HomeAssistantError):
    message = "Home Assistant sign-in failed. Check JARVIS_HA_TOKEN."
    code = "sign_in_failed"


class BadAnswer(HomeAssistantError):
    message = "Home Assistant sent an answer I could not read."
    code = "bad_answer"


@dataclass(frozen=True)
class Entity:
    entity_id: str
    state: str  # "on", "off", "unavailable", "unknown", ...
    friendly_name: str
    reported: str = ""  # Home Assistant's `last_reported`; it moves on each report, changed or not


def _entity(item: object) -> Entity | None:
    """None for anything but a well-formed light, switch or fan."""
    if not isinstance(item, dict):
        return None
    entity_id, state, attributes = item.get("entity_id"), item.get("state"), item.get("attributes")
    if not isinstance(entity_id, str) or not _ENTITY_ID.fullmatch(entity_id) or not isinstance(state, str):
        return None
    name = attributes.get("friendly_name") if isinstance(attributes, dict) else None
    reported = item.get("last_reported")
    return Entity(
        entity_id,
        state,
        name[:NAME_CHARS] if isinstance(name, str) and name else entity_id,
        reported if isinstance(reported, str) else "",
    )


class HomeAssistant:
    def __init__(self, http: HttpClient, url: str, token: str) -> None:
        self._http = http
        self._url = url.rstrip("/")
        self._token = token.strip()

    async def _call(self, method: str, path: str, body: dict[str, str] | None = None) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self._token}"}
        try:
            response = await self._http.request(method, f"{self._url}{path}", headers=headers, json=body)
        except ServiceTimeout as exc:
            raise NotResponding from exc
        except ServiceOffline as exc:
            raise Offline from exc
        if response.status_code in (401, 403):
            raise SignInFailed
        if not response.is_success:
            raise HomeAssistantError
        return response

    async def entities(self) -> dict[str, Entity]:
        """Every light, switch and fan, by entity id."""
        response = await self._call("GET", "/api/states")
        try:
            items: Any = response.json()
        except (ValueError, RecursionError) as exc:
            raise BadAnswer from exc
        if not isinstance(items, list):
            raise BadAnswer
        return {entity.entity_id: entity for item in items if (entity := _entity(item))}

    async def turn(self, entity_id: str, on: bool) -> None:
        """Ask for the change. Success here does not mean the device changed: read the state back."""
        domain = entity_id.split(".", 1)[0]
        service = "turn_on" if on else "turn_off"
        await self._call("POST", f"/api/services/{domain}/{service}", {"entity_id": entity_id})

    async def refresh(self, entity_id: str) -> None:
        """Have Home Assistant ask the device; its own polling is every 15 s."""
        await self._call("POST", "/api/services/homeassistant/update_entity", {"entity_id": entity_id})

    async def _polled(self) -> frozenset[str]:
        response = await self._call("POST", "/api/template", {"template": _POLLED})
        try:
            found = json.loads(response.text)
        except (ValueError, RecursionError) as exc:
            raise BadAnswer from exc
        if not isinstance(found, list):
            raise BadAnswer
        return frozenset(entity_id for entity_id in found if isinstance(entity_id, str))

    async def _asked(self, entity_id: str) -> bool:
        """False when the call itself did not come back, as with an integration that asks the device while we wait."""
        try:
            async with asyncio.timeout(ASK_S):
                await self.refresh(entity_id)
        except (TimeoutError, NotResponding):
            return False
        except (Offline, SignInFailed):
            raise
        except HomeAssistantError:
            pass  # what it knows is read next
        return True

    async def fresh(self, entity_ids: Iterable[str]) -> tuple[dict[str, Entity], set[str]]:
        """Ask the devices now. Every entity as then read, and the ids among `entity_ids` that did not answer."""
        ids = sorted(set(entity_ids))
        polled = await self._polled()
        answered = await asyncio.gather(*(self._asked(entity_id) for entity_id in ids))
        silent = {entity_id for entity_id, ok in zip(ids, answered, strict=True) if not ok}
        entities = await self.entities()
        # The call above made each entity report once by itself; the device's answer is the report after that one.
        waiting = {
            i: entities[i].reported
            for i in ids
            if i in polled and i not in silent and i in entities and entities[i].state != "unavailable"
        }
        loop = asyncio.get_running_loop()
        until = loop.time() + ASK_S
        while waiting and loop.time() < until:
            await asyncio.sleep(READ_EVERY_S)
            entities = await self.entities()
            waiting = {
                i: before
                for i, before in waiting.items()
                if i in entities and entities[i].state != "unavailable" and entities[i].reported == before
            }
        return entities, silent | set(waiting)
