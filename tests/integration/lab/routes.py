from __future__ import annotations

from fastapi import APIRouter, Depends

from core.context import Context
from core.skills.api import skill_context

router = APIRouter()


@router.get("/runs")
async def runs(ctx: Context = Depends(skill_context)) -> dict[str, int]:
    row = await ctx.db.fetch_one("SELECT count(*) AS total FROM lab_runs")
    assert row is not None
    return {"total": row["total"]}
