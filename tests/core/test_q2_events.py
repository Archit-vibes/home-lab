"""R-013: what is put on the schedule, without waiting for it."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

from apscheduler.job import Job
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from core.skills import events
from core.skills.events import run_event
from core.skills.manifest import Event
from tests.fakes.app import add_skill, history, running, shipped_skills

HANDLER = """
calls = []


async def brief(ctx):
    calls.append(1)
    if len(calls) == 1:
        raise RuntimeError("first-run-marker")
    return "second"
"""


def scheduled(client: Any) -> dict[str, Job]:
    state = client.app.state
    scheduler = AsyncIOScheduler(timezone=state.clock.zone)
    events.schedule(scheduler, state.skills, state.personalities, state.db, state.clock)
    return {job.id: job for job in scheduler.get_jobs()}


def test_a_cron_time_is_in_the_config_time_zone(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    add_skill(skills, "dawn", 'name: dawn\nevents: [{name: brief, cron: "0 8 * * *"}]\n', HANDLER)
    with running(tmp_path, skills_dir=skills) as client:
        job = scheduled(client)["dawn.brief"]
    due: datetime = job.trigger.get_next_fire_time(None, datetime(2027, 1, 1, tzinfo=UTC))
    assert due.astimezone(UTC) == datetime(2027, 1, 1, 2, 30, tzinfo=UTC)


def test_an_interval_event_is_due_after_its_seconds(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    add_skill(skills, "soon", "name: soon\nevents: [{name: brief, every_seconds: 45}]\n", HANDLER)
    with running(tmp_path, skills_dir=skills) as client:
        before = datetime.now(UTC)
        job = scheduled(client)["soon.brief"]
        due: datetime = job.trigger.get_next_fire_time(None, before)
    assert timedelta(0) < due - before <= timedelta(seconds=46)


def test_a_skill_that_is_not_set_up_has_nothing_scheduled(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    manifest = "name: unset\nrequires: {env: [JARVIS_NO_SUCH_VALUE]}\nevents: [{name: brief, every_seconds: 5}]\n"
    add_skill(skills, "unset", manifest, HANDLER)
    with running(tmp_path, skills_dir=skills) as client:
        assert "unset.brief" not in scheduled(client)


def test_a_failed_run_does_not_stop_the_next_one(tmp_path: Path) -> None:
    skills = shipped_skills(tmp_path)
    add_skill(skills, "twice", "name: twice\nevents: [{name: brief, every_seconds: 3600}]\n", HANDLER)
    with running(tmp_path, skills_dir=skills) as client:
        state = client.app.state  # type: ignore[attr-defined]
        event = Event(name="brief", every_seconds=3600)
        assert client.portal is not None
        run = partial(run_event, state.skills, state.personalities, state.db, state.clock, "twice", event)
        client.portal.call(run)
        client.portal.call(run)
        rows = [(row["status"], row["result"]) for row in history(client)]
    assert rows == [("ok", "second"), ("error", "Something went wrong with the twice skill.")]
