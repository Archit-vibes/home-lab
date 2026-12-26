"""A skill with placeholders, a question before acting, private text and an event, for the core tests."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from tests.fakes.app import add_skill, shipped_skills

MANIFEST = """
name: demo
actions:
  plan:
    params: [event, day, time]
    phrases: ["plan {event} on {day} at {time}"]
    confirm: true
    private: true
  peek:
    phrases: ["peek at secrets"]
    private: true
  whisper:
    params: [text]
    phrases: ["whisper {text}"]
    private: true
  switch_on:
    params: [name]
    phrases: ["turn {name} on"]
  switch_off:
    params: [name]
    phrases: ["turn {name} off"]
  launch:
    phrases: ["launch rocket"]
    confirm: true
  explode:
    params: [text]
    phrases: ["explode {text}"]
  ponder:
    phrases: ["ponder slowly"]
    confirm: true
"""

HANDLER = """
import asyncio

from core.skills.api import Confirmation, Reply, SkillError

calls = []
asking = asyncio.Event()  # set once `ponder` is working on its question
answer_now = asyncio.Event()


async def confirm_ponder(ctx):
    asking.set()
    await answer_now.wait()
    return "Really?"


async def ponder(ctx):
    calls.append(("ponder",))
    return "Pondered."


async def plan(ctx, event, day, time):
    calls.append(("plan", event, day, time))
    if event.startswith("fail"):
        raise SkillError("The calendar is offline.", summary="plan failed")
    if event.startswith("crash"):
        raise RuntimeError(f"cannot plan {event}")
    return Reply(f"Planned {event}.", summary="planned", fixed=True)


async def confirm_plan(ctx, event, day, time):
    if event.startswith("refuse"):
        raise SkillError(f"I will not plan {event}.")
    return Confirmation(f"Plan {event} on {day} at {time}?", {"event": event, "day": day, "time": time})


async def peek(ctx):
    return f"secret answer {ctx.config.get('word', '')}"


async def whisper(ctx, text):
    raise RuntimeError(text)


async def switch_on(ctx, name):
    calls.append(("on", name))
    return f"{name} is on."


async def switch_off(ctx, name):
    calls.append(("off", name))
    return f"{name} is off."


async def launch(ctx):
    calls.append(("launch",))
    return "Launched."


async def explode(ctx, text):
    raise RuntimeError(text)
"""


def with_demo(tmp_path: Path) -> Path:
    """A skills folder holding the shipped skills and `demo`."""
    skills = shipped_skills(tmp_path)
    add_skill(skills, "demo", MANIFEST, HANDLER)
    return skills


def calls() -> list[tuple[Any, ...]]:
    found: list[tuple[Any, ...]] = sys.modules["jarvis_skills.demo.handler"].calls
    return found


def module() -> Any:
    return sys.modules["jarvis_skills.demo.handler"]
