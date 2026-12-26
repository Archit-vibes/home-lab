"""Command editor, history, stats and backup (contracts sections 7 and 14)."""

from __future__ import annotations

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from starlette.datastructures import State

LAST_BACKUP = "backup_last"  # the settings key
BACKUP_JOB = "core.backup"  # no skill can be called `core`, so no event takes this id

from core.dashboard.routes import router  # noqa: E402 (the routes read the names above)

__all__ = ["BACKUP_JOB", "LAST_BACKUP", "router", "schedule"]


async def _daily_backup(state: State) -> None:
    from core.context import SafeLogger
    from core.dashboard import backup  # not at the top: `python -m core.dashboard.backup` would import it twice

    settings = state.settings
    await backup.run(state.db, settings.data_dir, settings.config.backup.keep, state.clock, SafeLogger())


def schedule(scheduler: AsyncIOScheduler, state: State) -> None:
    """Called at start. The backup runs at `backup.hour` in the config time zone (BL-22)."""
    scheduler.add_job(
        _daily_backup,
        CronTrigger(hour=state.settings.config.backup.hour, minute=0, timezone=state.clock.zone),
        args=(state,),
        id=BACKUP_JOB,
        coalesce=True,
        misfire_grace_time=None,  # however late, run it once
    )
