"""`GET /api/skills/notes/items`: every note, newest first, for the web screen."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from core.context import Context
from core.skills.api import skill_context

router = APIRouter()


@router.get("/items")
async def items(ctx: Context = Depends(skill_context)) -> dict[str, list[dict[str, object]]]:
    rows = await ctx.db.fetch_all("SELECT id, text, created_at FROM notes ORDER BY id DESC")
    return {"items": [dict(row) for row in rows]}
