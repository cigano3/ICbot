from __future__ import annotations

import asyncio
import json
import sys
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, Optional


Json = Dict[str, Any]


@dataclass(slots=True)
class PluginHandlers:
    on_start: Optional[Callable[[], Awaitable[None]]] = None
    on_stop: Optional[Callable[[], Awaitable[None]]] = None
    on_event: Optional[Callable[[str, Json], Awaitable[None]]] = None
    on_tick: Optional[Callable[[], Awaitable[None]]] = None


class PluginRuntime:
    """Minimal runtime for plugin subprocesses using JSON lines over stdio."""

    def __init__(self, handlers: PluginHandlers):
        self.handlers = handlers
        self._running = False

    async def send(self, payload: Json) -> None:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        await asyncio.get_event_loop().run_in_executor(None, sys.stdout.flush)

    async def _handle(self, msg: Json) -> None:
        t = msg.get("type")
        if t == "tick" and self.handlers.on_tick:
            await self.handlers.on_tick()
        elif t == "event" and self.handlers.on_event:
            name = str(msg.get("name"))
            payload = msg.get("payload") or {}
            await self.handlers.on_event(name, payload)

    async def run(self) -> None:
        self._running = True
        if self.handlers.on_start:
            await self.handlers.on_start()
        try:
            while self._running:
                line = await asyncio.get_event_loop().run_in_executor(None, sys.stdin.readline)
                if not line:
                    break
                try:
                    msg: Json = json.loads(line)
                except json.JSONDecodeError:
                    await self.send({"type": "error", "message": "invalid_json"})
                    continue
                await self._handle(msg)
        finally:
            if self.handlers.on_stop:
                await self.handlers.on_stop()


