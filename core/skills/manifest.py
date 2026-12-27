"""The shape of `skill.yaml` (contracts section 4)."""

from __future__ import annotations

from apscheduler.triggers.cron import CronTrigger
from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Requires(_Strict):
    env: list[str] = []
    config: list[str] = []


class Action(_Strict):
    params: list[str] = []
    phrases: list[str] = Field(min_length=1)
    confirm: bool = False
    private: bool = False
    close_match: bool = False  # may run on an unclear input that is close enough (D-075)


class Event(_Strict):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    every_seconds: int | None = Field(None, gt=0, le=366 * 24 * 3600)
    cron: str | None = None
    private: bool = False

    @model_validator(mode="after")
    def _one_schedule(self) -> Event:
        if (self.every_seconds is None) == (self.cron is None):
            raise ValueError("an event needs every_seconds or cron, not both")
        if self.cron is not None:
            CronTrigger.from_crontab(self.cron)  # raises on a bad line
        return self


class Manifest(_Strict):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    requires: Requires = Requires()
    actions: dict[str, Action] = {}
    events: list[Event] = []

    @model_validator(mode="after")
    def _event_names_differ(self) -> Manifest:
        if len({event.name for event in self.events}) != len(self.events):
            raise ValueError("two events have the same name")  # the scheduler would refuse to start
        return self
