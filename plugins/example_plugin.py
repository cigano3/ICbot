#!/usr/bin/env python
# capabilities: ["logging"]

from __future__ import annotations

import asyncio
import logging

from bot.plugin_api import PluginHandlers, PluginRuntime


logger = logging.getLogger("plugin.example")


async def on_start() -> None:
    logger.info("example_plugin_started")


async def on_tick() -> None:
    # Emit a heartbeat event to core via stdout JSON
    await runtime.send({"type": "event", "name": "heartbeat", "payload": {"ok": True}})


async def on_stop() -> None:
    logger.info("example_plugin_stopped")


handlers = PluginHandlers(
    on_start=on_start,
    on_stop=on_stop,
    on_tick=on_tick,
)


runtime: PluginRuntime


async def main() -> None:
    global runtime
    runtime = PluginRuntime(handlers)
    await runtime.run()


if __name__ == "__main__":
    asyncio.run(main())


