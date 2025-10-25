from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
import os
from typing import Optional

from .config import Config, load_config
from .logging_setup import setup_logging
from .plugin_host import PluginHost
from .storage import Storage
from .audit_queue import AuditQueue


logger = logging.getLogger(__name__)


@dataclass(slots=True)
class Core:
    """Async core loop that ticks and routes events to the plugin host."""

    config: Config
    storage: Storage
    plugin_host: PluginHost
    audit_queue: AuditQueue | None = None
    license_key: str = ""
    _task: Optional[asyncio.Task[None]] = None
    _running: bool = False

    async def start(self) -> None:
        if self._running:
            return
        setup_logging(use_json=self.config.log_json)
        await self.storage.init()
        if self.audit_queue is None:
            self.audit_queue = AuditQueue(self.storage)
        await self.audit_queue.start()
        self._running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info("core_started")

    async def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        if self._task:
            await self._task
        # unload plugins gracefully
        for pid in list(self.plugin_host.plugins.keys()):
            await self.plugin_host.unload_plugin(pid)
        if self.audit_queue:
            await self.audit_queue.stop()
        logger.info("core_stopped")

    def status(self) -> dict[str, str | int | bool]:
        return {
            "running": self._running,
            "plugins": len(self.plugin_host.plugins),
            "tick_interval_ms": self.config.tick_interval_ms,
        }

    async def _run_loop(self) -> None:
        try:
            while self._running:
                await self.plugin_host.broadcast_event({"type": "tick"})
                await asyncio.sleep(self.config.tick_interval_ms / 1000.0)
        except asyncio.CancelledError:  # graceful shutdown
            pass

    def _mask_key(self, key: str) -> str:
        if not key:
            return ""
        return key[:4] + ("*" * max(0, len(key) - 4))

    def check_subscription_status(self) -> dict:
        """Return stubbed subscription status with masked license key.

        active = True if a non-empty license_key exists, else False.
        masked_key keeps only the first 4 characters.
        """
        active = bool(self.license_key)
        return {
            "active": active,
            "masked_key": self._mask_key(self.license_key) if active else "",
        }

    async def process_plugin_message(self, plugin_id: str, name: str, payload: dict | None) -> None:
        """Process a plugin-emitted event after whitelist filtering in the host.

        Currently, this records an audit log entry. Future versions may route
        events to additional subsystems.
        """
        if self.storage:
            await self.storage.audit(f"plugin_event:{name}", plugin_id, json.dumps(payload or {})[:512])


async def create_core(config_path: Optional[str] = None) -> Core:
    cfg = load_config(config_path)
    storage = Storage(cfg.database_path)
    audit_queue = AuditQueue(storage)

    async def on_plugin_event(pid: str, name: str, payload: dict | None) -> None:
        # Enqueue to audit queue instead of synchronous DB write
        await audit_queue.enqueue(
            action=f"plugin_event:{name}",
            plugin_id=pid,
            details=json.dumps(payload or {})[:512],
        )

    host = PluginHost(cfg, storage, on_plugin_event=on_plugin_event, audit_queue=audit_queue)
    core = Core(cfg, storage, host)
    core.audit_queue = audit_queue
    core.license_key = os.getenv("BOT_LICENSE_KEY", "")
    return core


def main() -> None:
    async def _run() -> None:
        core = await create_core()
        await core.start()
        # Run until Ctrl+C
        try:
            while True:
                await asyncio.sleep(1.0)
        except KeyboardInterrupt:
            await core.stop()

    asyncio.run(_run())


if __name__ == "__main__":
    main()


