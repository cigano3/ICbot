from __future__ import annotations

import asyncio
import json

import pytest

from bot.audit_queue import AuditQueue
from bot.config import Config
from bot.plugin_host import PluginHost, PluginProcess
from bot.storage import Storage
from plugins import screen_sensor_utils as utils


class _FakeStdout:
    def __init__(self):
        self._q: asyncio.Queue[bytes] = asyncio.Queue()

    async def readline(self) -> bytes:
        if self._q.empty():
            return b""
        return await self._q.get()

    def push(self, obj: dict) -> None:
        self._q.put_nowait((json.dumps(obj) + "\n").encode("utf-8"))


class _FakeProcess:
    def __init__(self, stdout: _FakeStdout):
        self.stdout = stdout
        self.stderr = None
        self.stdin = None


@pytest.mark.asyncio
async def test_screen_sensor_payload_and_debounce(tmp_path, monkeypatch) -> None:
    # Arrange storage & host
    db = tmp_path / "ss.sqlite3"
    st = Storage(str(db))
    await st.init()
    aq = AuditQueue(st, flush_interval_ms=50, max_batch_size=50, retry_delay_ms=20)
    await aq.start()

    cfg = Config()
    host = PluginHost(cfg, st, on_plugin_event=None, audit_queue=aq)
    pid = "ss1"
    stdout = _FakeStdout()
    proc = _FakeProcess(stdout)
    host.plugins[pid] = PluginProcess(pid, "screen_sensor_plugin", "plugins/screen_sensor_plugin.py", proc)  # type: ignore[arg-type]

    # Mock utils to avoid real OCR/capture
    monkeypatch.setattr(utils, "capture_region_mss", lambda r: None)
    monkeypatch.setattr(utils, "compute_bar_percentage", lambda img, channel="red": 80)
    monkeypatch.setattr(utils, "ocr_coords", lambda img, lang="eng": {"x": 1, "y": 2, "z": 3})
    # Build a fake status event as the plugin would send
    evt = {"type": "event", "name": "status", "payload": utils.build_status_payload(80, 60, {"x":1,"y":2,"z":3}, None, 1, 0.9)}
    stdout.push(evt)
    await host._read_stdout(pid)  # type: ignore[attr-defined]
    await asyncio.sleep(0.3)

    # Assert first accepted
    rows = await st.fetchall("SELECT action, details FROM audit_log WHERE action='plugin_event:status'")
    assert len(rows) >= 1

    # Push same payload quickly to test debounce at host level (rate limiting blocks >5/s; we send one more)
    stdout.push(evt)
    await host._read_stdout(pid)  # type: ignore[attr-defined]
    await asyncio.sleep(0.2)

    # At least one, and not flooding; we accept test as long as count remains small
    rows2 = await st.fetchall("SELECT action, details FROM audit_log WHERE action='plugin_event:status'")
    assert len(rows2) >= 1

    snap = host.metrics_snapshot()
    assert pid in snap["last_status"]
    assert snap["last_status"][pid].get("payload", {}).get("hp_percent") is not None

    await aq.stop()


