#!/usr/bin/env python
# capabilities: ["logging", "safe_simulation"]

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict

from bot.plugin_api import PluginHandlers, PluginRuntime


logger = logging.getLogger("plugin.safe_action")

STATE: Dict[str, Any] = {
    "position": (0, 0),
}


async def on_start() -> None:
    logger.info("safe_action_started")


async def on_tick() -> None:
    x, y = STATE["position"]
    STATE["position"] = (x + 1, y)
    await runtime.send({"type": "event", "name": "heartbeat", "payload": {"pos": STATE["position"]}})


async def on_stop() -> None:
    logger.info("safe_action_stopped")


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


