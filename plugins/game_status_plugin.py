#!/usr/bin/env python
# capabilities: ["status_probe"]

from __future__ import annotations

import asyncio
import time
from typing import Any, Dict

from bot.plugin_api import PluginHandlers, PluginRuntime


runtime: PluginRuntime


async def on_start() -> None:
    pass


async def on_tick() -> None:
    payload: Dict[str, Any] = {
        "role": "game_status",
        "hp_percent": 87,
        "mana_percent": 42,
        "position": {"x": 123, "y": 456, "z": 7},
        "timestamp": int(time.time()),
    }
    await runtime.send({"type": "event", "name": "status", "payload": payload})


async def on_stop() -> None:
    pass


handlers = PluginHandlers(
    on_start=on_start,
    on_tick=on_tick,
    on_stop=on_stop,
)


async def main() -> None:
    global runtime
    runtime = PluginRuntime(handlers)
    await runtime.run()


if __name__ == "__main__":
    asyncio.run(main())


