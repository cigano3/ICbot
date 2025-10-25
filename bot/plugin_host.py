from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import uuid
from collections import deque
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Deque, Dict, Optional

import tomli

from .config import Config
from .audit_queue import AuditQueue


Json = Dict[str, Any]
logger = logging.getLogger(__name__)


@dataclass(slots=True)
class PluginProcess:
    id: str
    name: str
    path: str
    process: asyncio.subprocess.Process


class PluginHost:
    """Spawn and manage plugin subprocesses using JSON lines over stdio.

    - Validates declared capabilities and enforces message size/timeouts.
    - Handles backchannel events with whitelist, rate limits, and auditing via AuditQueue.
    - Supports restart policy on failure with cooldown and max restarts.
    - Tracks in-memory metrics for admin reporting.
    """

    def __init__(
        self,
        config: Config,
        storage: Optional["Storage"] = None,
        on_plugin_event: Optional[Callable[[str, str, dict | None], Awaitable[None]]] = None,
        audit_queue: Optional[AuditQueue] = None,
    ):
        self.config = config
        self.storage = storage
        self.audit_queue = audit_queue
        self.plugins: dict[str, PluginProcess] = {}
        self._failures: dict[str, int] = {}
        self._allowed_events: set[str] = {"notify", "log", "heartbeat", "status"}
        self._on_plugin_event = on_plugin_event
        # Metrics/state
        self._events_total: dict[str, int] = {}
        self._events_last60s: dict[str, Deque[float]] = {}
        self._per_sec_window: dict[str, Deque[float]] = {}
        self._last_heartbeat_at: dict[str, float] = {}
        # Maps plugin_id -> { source: str, payload: dict, timestamp: int }
        self._last_status_payload: dict[str, dict] = {}
        # Limits
        self._max_events_per_sec = 5
        self._max_payload_bytes = 16 * 1024

    async def _read_frontmatter_capabilities(self, path: str) -> list[str]:
        caps: list[str] = []
        try:
            with open(path, "r", encoding="utf-8") as f:
                for _ in range(20):
                    line = f.readline()
                    if not line:
                        break
                    if line.strip().startswith("#") and "capabilities:" in line:
                        # format: # capabilities: ["a", "b"]
                        try:
                            raw = line.split(":", 1)[1]
                            parsed = json.loads(raw.replace("'", '"'))
                            if isinstance(parsed, list):
                                caps = [str(x) for x in parsed]
                        except Exception:  # noqa: BLE001
                            pass
                        break
        except FileNotFoundError:
            pass
        return caps

    def _validate_capabilities(self, caps: list[str]) -> None:
        forbidden = set(self.config.forbidden_capabilities)
        requested = set(caps)
        intersection = forbidden.intersection(requested)
        if intersection:
            raise PermissionError(
                f"Forbidden capabilities requested: {sorted(intersection)}"
            )

    def _load_plugin_config(self, name: str) -> dict:
        """Safely load per-plugin config from plugins/<name>/config.toml.

        Returns an empty dict on error and logs a warning.
        """
        cfg_path = os.path.join("plugins", name, "config.toml")
        if not os.path.exists(cfg_path):
            logger.info("plugin_config_missing", extra={"plugin_name": name})
            return {}
        try:
            with open(cfg_path, "rb") as f:
                data = tomli.load(f)
            if not isinstance(data, dict):
                logger.warning("plugin_config_invalid", extra={"plugin_name": name})
                return {}
            return data
        except Exception as exc:  # noqa: BLE001
            logger.warning("plugin_config_load_error", extra={"plugin_name": name, "err": str(exc)})
            return {}

    async def load_plugin(self, path: str) -> str:
        caps = await self._read_frontmatter_capabilities(path)
        self._validate_capabilities(caps)

        python = sys.executable
        proc = await asyncio.create_subprocess_exec(
            python,
            path,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=os.getcwd(),
        )
        plugin_id = uuid.uuid4().hex
        name = os.path.splitext(os.path.basename(path))[0]
        _cfg = self._load_plugin_config(name)
        self.plugins[plugin_id] = PluginProcess(plugin_id, name, path, proc)
        await self.register_plugin(name, path)
        logger.info("plugin_loaded", extra={"plugin_id": plugin_id, "path": path, "plugin_name": name})
        if self.storage:
            await self.storage.audit("plugin_loaded", plugin_id, f"{name}:{path}")
        # metrics init
        self._events_total.setdefault(plugin_id, 0)
        self._events_last60s.setdefault(plugin_id, deque())
        self._per_sec_window.setdefault(plugin_id, deque())
        # readers/watchers
        asyncio.create_task(self._read_stdout(plugin_id))
        asyncio.create_task(self._read_stderr(plugin_id))
        asyncio.create_task(self._watch_plugin(plugin_id))
        return plugin_id

    async def unload_plugin(self, plugin_id: str) -> None:
        if plugin_id not in self.plugins:
            return
        proc = self.plugins[plugin_id].process
        if proc.stdin and not proc.stdin.is_closing():
            try:
                proc.stdin.write(json.dumps({"type": "shutdown"}).encode() + b"\n")
                await proc.stdin.drain()
            except Exception:  # noqa: BLE001
                pass
        try:
            await asyncio.wait_for(proc.wait(), timeout=1.0)
        except asyncio.TimeoutError:
            proc.kill()
        plugin = self.plugins.pop(plugin_id)
        await self.unregister_plugin(plugin.name)
        logger.info("plugin_unloaded", extra={"plugin_id": plugin_id, "plugin_name": plugin.name})
        if self.storage:
            await self.storage.audit("plugin_unloaded", plugin_id, plugin.name)
        # cleanup metrics state
        self._events_total.pop(plugin_id, None)
        self._events_last60s.pop(plugin_id, None)
        self._per_sec_window.pop(plugin_id, None)
        self._last_heartbeat_at.pop(plugin_id, None)

    async def send_event(self, plugin_id: str, event: Json) -> None:
        proc = self.plugins.get(plugin_id)
        if not proc or not proc.process.stdin:
            return
        data = json.dumps(event, ensure_ascii=False)
        if len(data.encode("utf-8")) > self.config.host_limits.max_message_bytes:
            raise ValueError("message too large")
        proc.process.stdin.write(data.encode("utf-8") + b"\n")
        await proc.process.stdin.drain()

    async def broadcast_event(self, event: Json) -> None:
        await asyncio.gather(
            *(self.send_event(pid, event) for pid in list(self.plugins.keys()))
        )

    async def register_plugin(self, name: str, path: str) -> None:
        """Persist plugin as loaded in storage."""
        if not self.storage:
            return
        plugin_id = None
        for pid, p in self.plugins.items():
            if p.name == name and p.path == path:
                plugin_id = pid
                break
        if not plugin_id:
            plugin_id = uuid.uuid4().hex
        await self.storage.upsert_plugin_loaded(plugin_id, name, path)

    async def unregister_plugin(self, name: str) -> None:
        """Mark plugin as unloaded in storage."""
        if not self.storage:
            return
        plugin_id = None
        for pid, p in self.plugins.items():
            if p.name == name:
                plugin_id = pid
                break
        await self.storage.set_plugin_unloaded(plugin_id or "", name)

    async def _read_stdout(self, plugin_id: str) -> None:
        plugin = self.plugins.get(plugin_id)
        if not plugin or not plugin.process.stdout:
            return
        while True:
            line = await plugin.process.stdout.readline()
            if not line:
                break
            try:
                msg = json.loads(line.decode("utf-8"))
            except json.JSONDecodeError:
                logger.warning("plugin_invalid_json", extra={"plugin_id": plugin_id})
                continue
            if isinstance(msg, dict) and msg.get("type") == "event":
                name = str(msg.get("name"))
                payload = msg.get("payload") or {}
                # Whitelist check
                if name not in self._allowed_events:
                    logger.warning(
                        "plugin_event_rejected", extra={"plugin_id": plugin_id, "event": name}
                    )
                    # Decision: log only (do not audit rejected to avoid abuse amplification)
                    continue
                # Payload size limit
                payload_json = json.dumps(payload, ensure_ascii=False)
                if len(payload_json.encode("utf-8")) > self._max_payload_bytes:
                    logger.warning(
                        "payload_too_large", extra={"plugin_id": plugin_id, "event": name}
                    )
                    continue
                # Rate limit 5 events/sec per plugin
                now = asyncio.get_event_loop().time()
                win = self._per_sec_window.setdefault(plugin_id, deque())
                while win and (now - win[0]) > 1.0:
                    win.popleft()
                if len(win) >= self._max_events_per_sec:
                    logger.warning(
                        "rate_limited", extra={"plugin_id": plugin_id, "event": name}
                    )
                    continue
                win.append(now)
                # Metrics updates
                self._events_total[plugin_id] = self._events_total.get(plugin_id, 0) + 1
                win60 = self._events_last60s.setdefault(plugin_id, deque())
                win60.append(now)
                while win60 and (now - win60[0]) > 60.0:
                    win60.popleft()
                if name == "heartbeat":
                    self._last_heartbeat_at[plugin_id] = now
                elif name == "status" and isinstance(payload, dict):
                    plugin_obj = self.plugins.get(plugin_id)
                    source_name = plugin_obj.name if plugin_obj else plugin_id
                    self._last_status_payload[plugin_id] = {
                        "source": source_name,
                        "payload": payload,
                        "timestamp": int(time.time()),
                    }
                # Enqueue audit record
                if self.audit_queue:
                    await self.audit_queue.enqueue(
                        action=f"plugin_event:{name}",
                        plugin_id=plugin_id,
                        details=payload_json[:512],
                    )
                # Optional callback
                if self._on_plugin_event:
                    try:
                        await self._on_plugin_event(plugin_id, name, payload)
                    except Exception:  # noqa: BLE001
                        logger.exception("plugin_event_callback_error")

    async def _read_stderr(self, plugin_id: str) -> None:
        plugin = self.plugins.get(plugin_id)
        if not plugin or not plugin.process.stderr:
            return
        while True:
            line = await plugin.process.stderr.readline()
            if not line:
                break
        
            logger.warning(
                "plugin_stderr", extra={"plugin_id": plugin_id, "line": line.decode("utf-8").strip()}
            )

    async def _watch_plugin(self, plugin_id: str) -> None:
        plugin = self.plugins.get(plugin_id)
        if not plugin:
            return
        try:
            rc = await plugin.process.wait()
        except Exception:  # noqa: BLE001
            rc = None
        if plugin_id in self.plugins:
            plugin = self.plugins[plugin_id]
            logger.warning(
                "plugin_exited", extra={"plugin_id": plugin_id, "returncode": rc, "plugin_name": plugin.name}
            )
            if self.storage:
                await self.storage.audit("plugin_exited", plugin_id, f"rc={rc}")
            policy = self.config.host_limits.restart.policy
            should_restart = (
                policy == "always" or (policy == "on-failure" and rc and isinstance(rc, int) and rc != 0)
            )
            if should_restart:
                failures = self._failures.get(plugin.name, 0) + 1
                self._failures[plugin.name] = failures
                if failures <= self.config.host_limits.restart.max_restarts:
                    await asyncio.sleep(self.config.host_limits.restart.cooldown_seconds)
                    try:
                        python = sys.executable
                        proc = await asyncio.create_subprocess_exec(
                            python,
                            plugin.path,
                            stdin=asyncio.subprocess.PIPE,
                            stdout=asyncio.subprocess.PIPE,
                            stderr=asyncio.subprocess.PIPE,
                            cwd=os.getcwd(),
                        )
                        self.plugins[plugin_id] = PluginProcess(plugin_id, plugin.name, plugin.path, proc)
                        await self.register_plugin(plugin.name, plugin.path)
                        asyncio.create_task(self._read_stdout(plugin_id))
                        asyncio.create_task(self._read_stderr(plugin_id))
                        asyncio.create_task(self._watch_plugin(plugin_id))
                        if self.storage:
                            await self.storage.audit("plugin_restarted", plugin_id, plugin.name)
                    except Exception as exc:  # noqa: BLE001
                        logger.error("plugin_restart_failed", extra={"plugin_id": plugin_id, "err": str(exc), "plugin_name": plugin.name})
                else:
                    logger.error("plugin_restart_limit_reached", extra={"plugin_id": plugin_id, "failures": failures})

    def metrics_snapshot(self) -> dict:
        """Return a snapshot of host-related metrics."""
        # Compute per-plugin rates from last60s
        rates = {
            pid: len(win) / 60.0 for pid, win in self._events_last60s.items()
        }
        return {
            "events_total": dict(self._events_total),
            "events_rate_last_60s": rates,
            "last_heartbeat_at": dict(self._last_heartbeat_at),
            "last_status": dict(self._last_status_payload),
        }


