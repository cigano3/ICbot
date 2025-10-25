from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Iterable, Optional, Tuple

import aiosqlite


MIGRATION_SQL = """
PRAGMA journal_mode = WAL;
CREATE TABLE IF NOT EXISTS plugins (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    path TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TIMESTAMP,
    stopped_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    action TEXT NOT NULL,
    plugin_id TEXT,
    details TEXT
);
"""


@dataclass(slots=True)
class Storage:
    """Async SQLite wrapper with minimal helpers and migrations."""

    db_path: str

    async def init(self) -> None:
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await db.executescript(MIGRATION_SQL)
            await db.commit()

    async def execute(self, sql: str, params: Iterable[Any] | None = None) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(sql, tuple(params or ()))
            await db.commit()

    async def fetchone(
        self, sql: str, params: Iterable[Any] | None = None
    ) -> Optional[Tuple[Any, ...]]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(sql, tuple(params or ())) as cursor:
                return await cursor.fetchone()

    async def fetchall(self, sql: str, params: Iterable[Any] | None = None) -> list[tuple[Any, ...]]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(sql, tuple(params or ())) as cursor:
                return await cursor.fetchall()

    async def audit(self, action: str, plugin_id: str | None, details: str | None = None) -> None:
        await self.execute(
            "INSERT INTO audit_log(action, plugin_id, details) VALUES (?, ?, ?)",
            (action, plugin_id, details),
        )

    async def audit_batch(self, records: list[tuple[str, str | None, str | None]]) -> None:
        """Insert multiple audit records in a single transaction."""
        if not records:
            return
        async with aiosqlite.connect(self.db_path) as db:
            await db.executemany(
                "INSERT INTO audit_log(action, plugin_id, details) VALUES (?, ?, ?)",
                records,
            )
            await db.commit()

    async def upsert_plugin_loaded(self, plugin_id: str, name: str, path: str) -> None:
        """Insert or update a plugin record as loaded and set started_at.

        If an existing row exists, update its status and started_at, and clear stopped_at.
        """
        await self.execute(
            (
                "INSERT INTO plugins(id, name, path, status, started_at, stopped_at)"
                " VALUES (?, ?, ?, 'loaded', CURRENT_TIMESTAMP, NULL)"
                " ON CONFLICT(id) DO UPDATE SET name=excluded.name, path=excluded.path,"
                " status='loaded', started_at=CURRENT_TIMESTAMP, stopped_at=NULL"
            ),
            (plugin_id, name, path),
        )
        await self.audit("plugin_state_loaded", plugin_id, name)

    async def set_plugin_unloaded(self, plugin_id: str, name: str | None = None) -> None:
        """Mark a plugin as unloaded and set stopped_at timestamp."""
        await self.execute(
            "UPDATE plugins SET status='unloaded', stopped_at=CURRENT_TIMESTAMP WHERE id = ?",
            (plugin_id,),
        )
        await self.audit("plugin_state_unloaded", plugin_id, name or "")

    async def count_audit(self) -> int:
        row = await self.fetchone("SELECT COUNT(1) FROM audit_log")
        return int(row[0]) if row and row[0] is not None else 0

    async def count_active_plugins(self) -> int:
        row = await self.fetchone(
            "SELECT COUNT(1) FROM plugins WHERE status = 'loaded'"
        )
        return int(row[0]) if row and row[0] is not None else 0


