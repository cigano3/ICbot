from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .storage import Storage


@dataclass(slots=True)
class AuditItem:
    timestamp: float
    action: str
    plugin_id: str | None
    details: str | None


class AuditQueue:
    """Single-writer audit queue with batching and retry behavior.

    Producers enqueue events; a background task flushes to SQLite in batches,
    either when the batch reaches `max_batch_size` or every `flush_interval_ms`.
    On failure (e.g. database locked), the writer retries after a short delay
    without dropping the batch.
    """

    def __init__(
        self,
        storage: Storage,
        flush_interval_ms: int = 200,
        max_batch_size: int = 20,
        retry_delay_ms: int = 200,
    ):
        self._storage = storage
        self._queue: asyncio.Queue[AuditItem] = asyncio.Queue()
        self._flush_interval_ms = flush_interval_ms
        self._max_batch_size = max_batch_size
        self._retry_delay_ms = retry_delay_ms
        self._task: Optional[asyncio.Task[None]] = None
        self._stopped = False
        self._write_failures = 0

    @property
    def depth(self) -> int:
        return self._queue.qsize()

    @property
    def write_failures(self) -> int:
        return self._write_failures

    async def start(self) -> None:
        if self._task is None:
            self._stopped = False
            self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        self._stopped = True
        if self._task:
            await self._task
            self._task = None

    async def enqueue(self, action: str, plugin_id: str | None, details: str | None) -> None:
        await self._queue.put(
            AuditItem(timestamp=time.time(), action=action, plugin_id=plugin_id, details=details)
        )

    async def _run(self) -> None:
        batch: List[AuditItem] = []
        last_flush = time.time()
        while not self._stopped or not self._queue.empty():
            timeout = max(0.0, (self._flush_interval_ms / 1000.0) - (time.time() - last_flush))
            try:
                item = await asyncio.wait_for(self._queue.get(), timeout=timeout)
                batch.append(item)
            except asyncio.TimeoutError:
                pass

            if len(batch) >= self._max_batch_size or (time.time() - last_flush) >= (
                self._flush_interval_ms / 1000.0
            ):
                if batch:
                    await self._flush_batch(batch)
                    batch = []
                    last_flush = time.time()

        if batch:
            await self._flush_batch(batch)

    async def _flush_batch(self, batch: List[AuditItem]) -> None:
        records: List[Tuple[str, str | None, str | None]] = [
            (item.action, item.plugin_id, item.details) for item in batch
        ]
        while True:
            try:
                await self._storage.audit_batch(records)
                break
            except Exception:
                self._write_failures += 1
                await asyncio.sleep(self._retry_delay_ms / 1000.0)


