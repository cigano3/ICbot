from __future__ import annotations

import asyncio
import json
from typing import List

import pytest

from bot.audit_queue import AuditQueue
from bot.config import Config
from bot.plugin_host import PluginHost, PluginProcess
from bot.storage import Storage


class _FakeStdout:
    def __init__(self, lines: List[bytes]):
        self._q: asyncio.Queue[bytes] = asyncio.Queue()
        for line in lines:
            self._q.put_nowait(line)

    async def readline(self) -> bytes:
        if self._q.empty():
            return b""
        return await self._q.get()


class _FakeProcess:
    def __init__(self, stdout: _FakeStdout):
        self.stdout = stdout
        self.stderr = None
        self.stdin = None


def _make_event_line(name: str, payload: dict) -> bytes:
    return (json.dumps({"type": "event", "name": name, "payload": payload}) + "\n").encode(
        "utf-8"
    )


@pytest.mark.asyncio
async def test_rate_limit_per_plugin(tmp_path) -> None:
    # Arrange: storage + audit queue + host with fake plugin
    db = tmp_path / "rl.sqlite3"
    storage = Storage(str(db))
    await storage.init()
    aq = AuditQueue(storage, flush_interval_ms=50, max_batch_size=100, retry_delay_ms=20)
    await aq.start()

    cfg = Config()
    host = PluginHost(cfg, storage, on_plugin_event=None, audit_queue=aq)

    plugin_id = "pid-1"
    name = "pname"
    path = "ppath"
    # 10 heartbeat events quickly
    lines = [_make_event_line("heartbeat", {"n": i}) for i in range(10)]
    fake_stdout = _FakeStdout(lines)
    fake_proc = _FakeProcess(fake_stdout)
    host.plugins[plugin_id] = PluginProcess(plugin_id, name, path, fake_proc)  # type: ignore[arg-type]

    # Act: process stdout once (it will drain all lines)
    await host._read_stdout(plugin_id)  # type: ignore[attr-defined]
    # allow audit queue to flush
    await asyncio.sleep(0.3)

    # Assert: only first 5 accepted (rate limit 5/s)
    row = await storage.fetchone(
        "SELECT COUNT(1) FROM audit_log WHERE action = 'plugin_event:heartbeat'"
    )
    accepted = int(row[0]) if row else 0
    assert 0 < accepted <= 5

    # Metrics reflect accepted count
    snap = host.metrics_snapshot()
    assert plugin_id in snap["events_total"]
    assert 0 < snap["events_total"][plugin_id] <= 5
    assert snap["events_rate_last_60s"].get(plugin_id, 0.0) > 0.0

    await aq.stop()


@pytest.mark.asyncio
async def test_payload_size_limit(tmp_path) -> None:
    # Arrange
    db = tmp_path / "pl.sqlite3"
    storage = Storage(str(db))
    await storage.init()
    aq = AuditQueue(storage, flush_interval_ms=50, max_batch_size=50, retry_delay_ms=20)
    await aq.start()

    cfg = Config()
    host = PluginHost(cfg, storage, on_plugin_event=None, audit_queue=aq)

    plugin_id = "pid-2"
    name = "pname2"
    path = "ppath2"
    big_payload = {"blob": "A" * 20000}
    lines = [_make_event_line("notify", big_payload)]
    fake_stdout = _FakeStdout(lines)
    fake_proc = _FakeProcess(fake_stdout)
    host.plugins[plugin_id] = PluginProcess(plugin_id, name, path, fake_proc)  # type: ignore[arg-type]

    # Act
    await host._read_stdout(plugin_id)  # type: ignore[attr-defined]
    await asyncio.sleep(0.2)

    # Assert: rejected → not audited and not counted
    row = await storage.fetchone(
        "SELECT COUNT(1) FROM audit_log WHERE action LIKE 'plugin_event:%'"
    )
    count = int(row[0]) if row else 0
    assert count == 0

    snap = host.metrics_snapshot()
    assert snap["events_total"].get(plugin_id, 0) == 0

    await aq.stop()


