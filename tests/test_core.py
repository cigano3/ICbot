from __future__ import annotations

import asyncio

import pytest

from bot.core import create_core


@pytest.mark.asyncio
async def test_core_start_stop_status(tmp_path) -> None:
    core = await create_core()
    await core.start()
    status = core.status()
    assert status["running"] is True
    await core.stop()
    assert core.status()["running"] is False


