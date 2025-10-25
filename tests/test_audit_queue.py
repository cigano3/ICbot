from __future__ import annotations

import asyncio
from typing import List, Tuple

import pytest

from bot.audit_queue import AuditQueue
from bot.storage import Storage


@pytest.mark.asyncio
async def test_audit_queue_flush_by_time(tmp_path) -> None:
    db = tmp_path / "aq.sqlite3"
    storage = Storage(str(db))
    await storage.init()

    aq = AuditQueue(storage, flush_interval_ms=50, max_batch_size=10, retry_delay_ms=20)
    await aq.start()

    await aq.enqueue("e1", "p1", "d1")
    await aq.enqueue("e2", "p2", "d2")
    await aq.enqueue("e3", "p3", "d3")

    # Allow time-based flush to trigger
    await asyncio.sleep(0.2)

    cnt = await storage.fetchone("SELECT COUNT(1) FROM audit_log")
    assert cnt is not None and int(cnt[0]) >= 3
    assert aq.depth == 0
    assert aq.write_failures == 0

    await aq.stop()


@pytest.mark.asyncio
async def test_audit_queue_retry_on_failure(monkeypatch, tmp_path) -> None:
    db = tmp_path / "aq_retry.sqlite3"
    storage = Storage(str(db))
    await storage.init()

    aq = AuditQueue(storage, flush_interval_ms=50, max_batch_size=10, retry_delay_ms=20)

    # Monkeypatch audit_batch to fail once
    original_func = Storage.audit_batch
    state = {"calls": 0}

    async def fail_once(self: Storage, records: List[Tuple[str, str | None, str | None]]) -> None:
        state["calls"] += 1
        if state["calls"] == 1:
            raise Exception("simulate lock")
        await original_func(self, records)

    # Patch the class method so instances use the failing wrapper first
    monkeypatch.setattr(Storage, "audit_batch", fail_once)

    await aq.start()
    await aq.enqueue("e1", "p1", "d1")
    await aq.enqueue("e2", "p2", "d2")

    # Allow first failure and retry to happen
    await asyncio.sleep(0.5)

    cnt = await storage.fetchone("SELECT COUNT(1) FROM audit_log")
    assert cnt is not None and int(cnt[0]) >= 2
    assert aq.write_failures >= 1
    assert aq.depth == 0

    await aq.stop()


