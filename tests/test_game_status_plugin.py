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
        self._q.put_nowait((json.dumps(obj) + "\n").encode("utf-8"))


class _FakeProcess:
    def __init__(self, stdout: _FakeStdout):
        self.stdout = stdout
        self.stderr = None
        self.stdin = None


@pytest.mark.asyncio
async def test_game_status_flow(tmp_path) -> None:
    # Arrange
    db = tmp_path / "status.sqlite3"
    storage = Storage(str(db))
    await storage.init()
    aq = AuditQueue(storage, flush_interval_ms=50, max_batch_size=50, retry_delay_ms=20)
    await aq.start()

    cfg = Config()
    host = PluginHost(cfg, storage, on_plugin_event=None, audit_queue=aq)

    plugin_id = "status1"
    stdout = _FakeStdout()
    proc = _FakeProcess(stdout)
    host.plugins[plugin_id] = PluginProcess(plugin_id, "game_status_plugin", "plugins/game_status_plugin.py", proc)  # type: ignore[arg-type]

    # Two status messages
    payload1 = {
        "role": "game_status",
        "hp_percent": 87,
        "mana_percent": 42,
        "position": {"x": 123, "y": 456, "z": 7},
        "timestamp": int(time.time()),
    }
    payload2 = dict(payload1)
    payload2["timestamp"] = payload1["timestamp"] + 1
    stdout.push_json({"type": "event", "name": "status", "payload": payload1})
    stdout.push_json({"type": "event", "name": "status", "payload": payload2})

    # Act: process lines
    await host._read_stdout(plugin_id)  # type: ignore[attr-defined]
    await asyncio.sleep(0.3)

    # Assert: audit
    rows = await storage.fetchall(
        "SELECT action, details FROM audit_log WHERE action='plugin_event:status'"
    )
    assert len(rows) >= 2
    assert any("\"role\": \"game_status\"" in (d or "") for _, d in rows)

    # Metrics include last_status
    snap = host.metrics_snapshot()
    assert plugin_id in snap["events_total"] and snap["events_total"][plugin_id] >= 2
    assert plugin_id in snap["last_status"]
    last = snap["last_status"][plugin_id]
    assert isinstance(last.get("timestamp"), int)
    assert last.get("source") == "game_status_plugin"
    assert last.get("payload", {}).get("role") == "game_status"

    await aq.stop()


