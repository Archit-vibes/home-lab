"""`/api/skills/reminders/items`: the coming reminders and cancelling one, for the web screen."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from core.context import Context, iso_utc
from core.skills.api import ApiError, skill_context

from .handler import cancel, upcoming

router = APIRouter()


@router.get("/items")
async def items(ctx: Context = Depends(skill_context)) -> dict[str, list[dict[str, object]]]:
    return {"items": [{"id": i.id, "text": i.text, "due_at": iso_utc(i.due)} for i in await upcoming(ctx)]}


@router.delete("/items/{id}")
async def delete(id: int, ctx: Context = Depends(skill_context)) -> dict[str, str]:
    said = await cancel(ctx, id)
    if said is None:
        raise ApiError("not_found", "That reminder is no longer coming.")
    return {"message": said}
