"""Scheduled skill events. A returned text or a failure goes to history; nothing is pushed (D-024)."""

from __future__ import annotations

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from core import history
from core.context import Clock
from core.db import Database
from core.personalities import Personalities
from core.skills import Skills
from core.skills.manifest import Event


async def run_event(
    skills: Skills, personalities: Personalities, db: Database, clock: Clock, skill: str, event: str
) -> None:
    status = "ok"
    try:
        context = skills.context(skill, await personalities.active())
        text = (await skills.run(skill, event, {}, context)).text
    except Exception as exc:
        text, status = skills.failure(skill, exc).message, "error"
    if text:
        action = f"{skill}.{event}"
        await history.add(db, clock, heard=None, action=action, result=text, status=status, source="event")


def _trigger(event: Event, clock: Clock) -> IntervalTrigger | CronTrigger:
    if event.cron is not None:
        return CronTrigger.from_crontab(event.cron, timezone=clock.zone)
    return IntervalTrigger(seconds=event.every_seconds or 0, timezone=clock.zone)


def schedule(
    scheduler: AsyncIOScheduler, skills: Skills, personalities: Personalities, db: Database, clock: Clock
) -> None:
    """A skill that is not set up has nothing to run, so its events are left out."""
    for skill in skills.all():
        if skills.missing(skill.name):
            continue
        for event in skill.manifest.events:
            scheduler.add_job(
                run_event,
                _trigger(event, clock),
                args=(skills, personalities, db, clock, skill.name, event.name),
                id=f"{skill.name}.{event.name}",
                coalesce=True,
                misfire_grace_time=60,
            )
