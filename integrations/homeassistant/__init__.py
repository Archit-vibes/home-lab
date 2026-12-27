"""Home Assistant's REST API (contracts sections 11 and 14): read states, switch a light, switch or fan, refresh.

One try per call: no retry, so a wrong token is not tried again and again (R-129).

`homeassistant.update_entity` on a WiZ device answers at once: the entity reports once by itself, Home Assistant asks
the device 0.35 s later and reports again only if it answers (after 13 s of silence it says `unavailable`). So a device
answered when two new report times are seen. Reads go out while the refresh is still on its way, so that a slow Home
Assistant serves one between the two reports. If the only new one arrived after 0.35 s it may be either: ask again.
`/api/states` cannot show that: its `last_reported` stays still while the state does not change (it keeps the JSON it
made of a state). A template reads the live value (all seen, 2026.12.3).
"""

from __future__ import annotations

import asyncio
import json
import re
import weakref
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

import httpx

from core.context import HttpClient, ServiceOffline, ServiceTimeout

DOMAINS = ("light", "switch", "fan")
_ENTITY_ID = re.compile(rf"(?:{'|'.join(DOMAINS)})\.[a-z0-9_]+")  # also keeps the id safe to put in a path
NAME_CHARS = 100  # a friendly name is outside text: cut, never trusted to be short
ASK_S = 3.0  # how long a device may take to report after being asked
AGAIN_S = 2.0  # the same for a second ask; shorter, to keep the devices list within 10 s (R-122)
ANSWER_S = 0.35  # Home Assistant asks the device this long after the refresh: a read in before that lacks the answer
FIRST_READ_S = 0.05  # after the refresh is sent, so that it is served second
READ_EVERY_S = 0.25
# `last_reported` of each available entity of the integration that reports again when it answers update_entity.
_REPORTED = (
    "{% set found = namespace(pairs=[]) %}"
    "{% for id in integration_entities('wiz') if states[id] and states[id].state != 'unavailable' %}"
    "{% set found.pairs = found.pairs + [[id, states[id].last_reported.isoformat()]] %}"
    "{% endfor %}{{ dict(found.pairs) | to_json }}"
)
# The checks under way. A second asker joins one: its own update_entity would look like the device's answer.
_checks: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, asyncio.Task[bool]]] = (
    weakref.WeakKeyDictionary()
)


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


def _entity(item: object) -> Entity | None:
    """None for anything but a well-formed light, switch or fan."""
    if not isinstance(item, dict):
        return None
    entity_id, state, attributes = item.get("entity_id"), item.get("state"), item.get("attributes")
    if not isinstance(entity_id, str) or not _ENTITY_ID.fullmatch(entity_id) or not isinstance(state, str):
        return None
    name = attributes.get("friendly_name") if isinstance(attributes, dict) else None
    return Entity(entity_id, state, name[:NAME_CHARS] if isinstance(name, str) and name else entity_id)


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

    async def _reported(self, after: float = 0) -> dict[str, str]:
        await asyncio.sleep(after)
        response = await self._call("POST", "/api/template", {"template": _REPORTED})
        try:
            found = json.loads(response.text)
        except (ValueError, RecursionError) as exc:
            raise BadAnswer from exc
        if not isinstance(found, dict):
            raise BadAnswer
        return found

    async def _ask(self, entity_id: str, within: float) -> bool | None:
        """Refresh once. True if the device answered, False if not, None if a slow read leaves that open."""
        before = (await self._reported()).get(entity_id)
        loop = asyncio.get_running_loop()
        sent = loop.time()
        refresh = asyncio.create_task(self.refresh(entity_id))
        reads: list[asyncio.Task[dict[str, str]]] = []
        try:
            if before is None:  # not a WiZ entity, or unavailable: what is read next is all there is
                try:
                    async with asyncio.timeout(within):
                        await refresh
                except (TimeoutError, NotResponding):
                    return False
                except (Offline, SignInFailed):
                    raise
                except HomeAssistantError:
                    pass  # what it knows is read next
                return True
            times = int((within - FIRST_READ_S) / READ_EVERY_S) + 1
            reads = [asyncio.create_task(self._reported(FIRST_READ_S + n * READ_EVERY_S)) for n in range(times)]
            new: set[str] = set()
            late = False
            try:
                for read in asyncio.as_completed(reads, timeout=within):
                    found = (await read).get(entity_id)
                    if found is None:  # unavailable by now, and read as that next
                        return True
                    if found == before:
                        continue
                    if not new:
                        late = loop.time() - sent > ANSWER_S
                    new.add(found)
                    if len(new) > 1:
                        return True
            except TimeoutError:
                pass
            return None if late else False
        finally:
            for task in (refresh, *reads):
                task.cancel()
            await asyncio.gather(refresh, *reads, return_exceptions=True)

    async def _answers(self, entity_id: str) -> bool:
        """Ask the device, and once more if a slow Home Assistant hid whether it answered. Unproven is False (R-123)."""
        answered = await self._ask(entity_id, ASK_S)
        if answered is None:
            answered = await self._ask(entity_id, AGAIN_S)
        return answered is True

    async def _checked(self, entity_id: str) -> bool:
        checks = _checks.setdefault(asyncio.get_running_loop(), {})
        check = checks.get(entity_id)
        if check is None or check.done():
            check = checks[entity_id] = asyncio.create_task(self._answers(entity_id))
        return await asyncio.shield(check)

    async def fresh(self, entity_ids: Iterable[str]) -> tuple[dict[str, Entity], set[str]]:
        """Ask the devices now. Every entity as then read, and the ids among `entity_ids` that did not answer."""
        ids = sorted(set(entity_ids))
        await self.entities()  # one call first: a wrong token or a stopped Home Assistant is met once (R-129)
        answered = await asyncio.gather(*(self._checked(entity_id) for entity_id in ids))
        silent = {entity_id for entity_id, ok in zip(ids, answered, strict=True) if not ok}
        return await self.entities(), silent
