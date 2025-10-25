from __future__ import annotations

import asyncio
import sys

import pytest

from bot.config import Config
from bot.plugin_host import PluginHost


@pytest.mark.asyncio
async def test_load_unload_example_plugin(tmp_path) -> None:
    cfg = Config()
    host = PluginHost(cfg)
    plugin_path = "plugins/example_plugin.py"
    pid = await host.load_plugin(plugin_path)
    assert pid in host.plugins
    await host.unload_plugin(pid)
    assert pid not in host.plugins


