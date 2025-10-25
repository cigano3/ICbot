#!/usr/bin/env python
# capabilities: ["logging"]
"""
Template para criação de novo plugin.

Exemplo de config TOML (opcional):

[[plugin]]
id = "my_plugin"
path = "plugins/my_plugin.py"

"""

from __future__ import annotations

import asyncio
from bot.plugin_api import PluginHandlers, PluginRuntime


async def on_start() -> None:
    pass


async def on_tick() -> None:
    pass


async def on_event(name: str, payload: dict) -> None:
    pass


async def on_stop() -> None:
    pass


handlers = PluginHandlers(
    on_start=on_start,
    on_tick=on_tick,
    on_event=on_event,
    on_stop=on_stop,
)


async def main() -> None:
    runtime = PluginRuntime(handlers)
    await runtime.run()


if __name__ == "__main__":
    asyncio.run(main())


