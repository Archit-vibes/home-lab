import asyncio
import threading

import pytest

from core import models


async def test_one_thread_per_kind_and_kinds_overlap() -> None:
    both = threading.Barrier(2, timeout=5)

    def meet() -> str:
        both.wait()
        return threading.current_thread().name

    first, second = await asyncio.gather(models.run("stt", meet), models.run("speaker", meet))
    assert first != second
    assert await models.run("stt", lambda: threading.current_thread().name) == first
    assert await models.run("stt", max, 1, 2) == 2


async def test_errors_and_keywords() -> None:
    with pytest.raises(models.FaceError) as found:
        await models.run("face", _no_face)
    assert found.value.faces == 0
    with pytest.raises(TypeError):
        await models.run("face", sorted, [1], reverse=True)


def _no_face() -> None:
    raise models.FaceError(0)
