from __future__ import annotations

import asyncio
from typing import Optional

import os
import time
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, status, Request
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from bot.core import create_core
from bot.storage import Storage


security = HTTPBasic(auto_error=False)
app = FastAPI(title="IC Bot Admin (MVP)", version="0.1.0")
_started_at = time.time()


def _auth(request: Request, credentials: HTTPBasicCredentials | None = Depends(security)) -> None:
    token_env = os.getenv("ADMIN_TOKEN")
    token_header = request.headers.get("X-Admin-Token")
    if token_env and token_header and token_header == token_env:
        return
    user = os.getenv("ADMIN_USER") or "admin"
    pwd = os.getenv("ADMIN_PASS") or "admin"
    if not credentials or not (credentials.username == user and credentials.password == pwd):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized")


_RATE = {}


async def rate_limiter(request: Request) -> None:
    # Simple 10 req/min per IP
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    window = int(now // 60)
    key = (ip, window)
    count = _RATE.get(key, 0) + 1
    _RATE[key] = count
    if count > 10:
        raise HTTPException(status_code=429, detail="Too Many Requests")


# Note: No global core instance on import. Endpoints call create_core() dynamically.


@app.get("/status")
async def get_status(_: None = Depends(_auth), __: None = Depends(rate_limiter)) -> dict:
    core = await create_core()
    return core.status()


@app.get("/plugins")
async def list_plugins(_: None = Depends(_auth), __: None = Depends(rate_limiter)) -> dict:
    core = await create_core()
    return {"plugins": list(core.plugin_host.plugins.keys())}


@app.get("/metrics")
async def metrics(_: None = Depends(_auth), __: None = Depends(rate_limiter)) -> dict:
    core = await create_core()
    storage = core.storage
    # Active plugins: based on current host state
    active = len(core.plugin_host.plugins)
    # Audit counters and uptime
    logs = await storage.count_audit()
    uptime = int(time.time() - _started_at)
    host_metrics = core.plugin_host.metrics_snapshot()
    aq_depth = core.audit_queue.depth if core.audit_queue else 0
    aq_failures = core.audit_queue.write_failures if core.audit_queue else 0
    # Build ordered response (Python 3.11 preserves insertion order)
    resp = {
        "active_plugins": active,
        "uptime_seconds": uptime,
        "queue_depth": aq_depth,
        "audit_write_failures": aq_failures,
        "events_total": host_metrics.get("events_total", {}),
        "events_rate_last_60s": host_metrics.get("events_rate_last_60s", {}),
        "last_status": host_metrics.get("last_status", {}),
        "last_heartbeat_at": host_metrics.get("last_heartbeat_at", {}),
        "audit_log_count": logs,
    }
    return resp


@app.get("/subscription")
async def subscription(_: None = Depends(_auth), __: None = Depends(rate_limiter)) -> dict:
    core = await create_core()
    status = core.check_subscription_status()
    return {
        "active": bool(status.get("active", False)),
        "masked_key": str(status.get("masked_key", "")),
        "timestamp": int(time.time()),
    }


# Note: This server is for development/admin only. Protect it before production use.


