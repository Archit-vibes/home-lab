"""Command editor, history, stats and backup: empty in wave 1 (contracts section 7)."""

from __future__ import annotations

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import APIRouter
from starlette.datastructures import State

router = APIRouter()


def schedule(scheduler: AsyncIOScheduler, state: State) -> None:
    """Called at start, for the backup job."""
