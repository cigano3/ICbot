#!/usr/bin/env python
# capabilities: ["keep_alive"]

from __future__ import annotations

import asyncio
import sys
import time
from typing import Any, Dict

from bot.plugin_api import PluginHandlers, PluginRuntime


START_TS = time.time()
runtime: PluginRuntime


async def perform_keepalive_action() -> None:
    # For now, only emit a simple stderr line to simulate an action
    sys.stderr.write("[anti_idle] keepalive tick\n")
    await asyncio.get_event_loop().run_in_executor(None, sys.stderr.flush)


async def on_start() -> None:
    # No special initialization needed for now
    pass


async def on_tick() -> None:
    await perform_keepalive_action()
    payload: Dict[str, Any] = {
        "role": "anti_idle",
        "uptime_sec": int(time.time() - START_TS),
        "last_action": "keepalive_sent",
    }
    await runtime.send({"type": "event", "name": "heartbeat", "payload": payload})


async def on_stop() -> None:
    # No specific cleanup required
    pass


handlers = PluginHandlers(
    on_start=on_start,
    on_stop=on_stop,
    on_tick=on_tick,
)


async def main() -> None:
    global runtime
    runtime = PluginRuntime(handlers)
    await runtime.run()


if __name__ == "__main__":
    asyncio.run(main())


