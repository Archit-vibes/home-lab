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
from core.skills.api import PRIVATE
from core.skills.manifest import Event


async def run_event(
    skills: Skills, personalities: Personalities, db: Database, clock: Clock, skill: str, event: Event
) -> None:
    status, summary = "ok", None
    try:
        context = skills.context(skill, await personalities.active())
        reply = await skills.run(skill, event.name, {}, context)
        text, summary = reply.text, reply.summary
    except Exception as exc:
        error = skills.failure(skill, exc)
        text, summary, status = error.message, error.summary, "error"
    if text:
        action = f"{skill}.{event.name}"
        if event.private:
            text = summary or PRIVATE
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
                args=(skills, personalities, db, clock, skill.name, event),
                id=f"{skill.name}.{event.name}",
                coalesce=True,
                misfire_grace_time=60,
            )
