from __future__ import annotations

import asyncio
import json
import time

import pytest

from bot.audit_queue import AuditQueue
from bot.config import Config
from bot.plugin_host import PluginHost, PluginProcess
from bot.storage import Storage


class _FakeStdout:
    def __init__(self):
        self._q: asyncio.Queue[bytes] = asyncio.Queue()

    async def readline(self) -> bytes:
        if self._q.empty():
            return b""
        return await self._q.get()

    def push_json(self, obj: dict) -> None:
        line = (json.dumps(obj) + "\n").encode("utf-8")
        self._q.put_nowait(line)


class _FakeProcess:
    def __init__(self, stdout: _FakeStdout):
        self.stdout = stdout
        self.stderr = None
        self.stdin = None


@pytest.mark.asyncio
async def test_anti_idle_heartbeat_end_to_end(tmp_path) -> None:
    # Arrange core components
    db = tmp_path / "anti.sqlite3"
    storage = Storage(str(db))
    await storage.init()
    aq = AuditQueue(storage, flush_interval_ms=50, max_batch_size=50, retry_delay_ms=20)
    await aq.start()

    cfg = Config()
    host = PluginHost(cfg, storage, on_plugin_event=None, audit_queue=aq)

    plugin_id = "anti1"
    proc_stdout = _FakeStdout()
    proc = _FakeProcess(proc_stdout)
    host.plugins[plugin_id] = PluginProcess(plugin_id, "anti_idle_plugin", "plugins/anti_idle_plugin.py", proc)  # type: ignore[arg-type]

    # Simulate two heartbeats spaced in time
    base_payload = {
        "role": "anti_idle",
        "uptime_sec": 0,
        "last_action": "keepalive_sent",
    }
    proc_stdout.push_json({"type": "event", "name": "heartbeat", "payload": base_payload})
    await host._read_stdout(plugin_id)  # type: ignore[attr-defined]
    await asyncio.sleep(0.1)
    payload2 = dict(base_payload)
    payload2["uptime_sec"] = 1
    proc_stdout.push_json({"type": "event", "name": "heartbeat", "payload": payload2})
    await host._read_stdout(plugin_id)  # type: ignore[attr-defined]

    # Allow AuditQueue flush
    await asyncio.sleep(0.3)

    # Assert audit entries
    rows = await storage.fetchall(
        "SELECT action, details FROM audit_log WHERE action='plugin_event:heartbeat'"
    )
    assert len(rows) >= 2
    # Find at least one with role=anti_idle
    found_role = any("\"role\": \"anti_idle\"" in (details or "") for _, details in rows)
    assert found_role is True

    # Metrics reflect last heartbeat
    snap = host.metrics_snapshot()
    assert plugin_id in snap["last_heartbeat_at"]
    assert plugin_id in snap["events_total"] and snap["events_total"][plugin_id] >= 2

    await aq.stop()


