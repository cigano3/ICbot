from __future__ import annotations

import time
import asyncio
from fastapi.testclient import TestClient


def test_metrics_response_structure(monkeypatch):
    """Garante ordem das chaves e formato enriquecido de last_status."""

    # --- mocks / stubs básicos ---

    class DummyAuditQueue:
        def __init__(self) -> None:
            self.depth = 3
            self.write_failures = 1

    class DummyStorage:
        async def count_audit(self) -> int:  # matches async usage in server
            return 42

    class DummyPluginObj:
        def __init__(self, plugin_id: str, name: str) -> None:
            self.id = plugin_id
            self.name = name

    class DummyPluginHost:
        def __init__(self) -> None:
            # plugins ativos simulados
            self.plugins = {
                "sensor_plugin": DummyPluginObj("sensor_plugin", "screen_sensor_plugin"),
                "idle_plugin": DummyPluginObj("idle_plugin", "anti_idle_plugin"),
            }
            # heartbeat simulado
            self._last_heartbeat_at = {
                "sensor_plugin": 1234567890,
                "idle_plugin": 1234567895,
            }
            # status enriquecido simulado
            self._last_status_payload = {
                "sensor_plugin": {
                    "source": "screen_sensor_plugin",
                    "payload": {"hp": 80, "mana": 55},
                    "timestamp": 1234567890,
                },
                "idle_plugin": {
                    "source": "anti_idle_plugin",
                    "payload": {"idle_active": True},
                    "timestamp": 1234567895,
                },
            }
            self._events_total = {"sensor_plugin": 7, "idle_plugin": 2}
            self._events_last60s = {"sensor_plugin": [], "idle_plugin": []}

        def metrics_snapshot(self) -> dict:
            return {
                "events_total": dict(self._events_total),
                "events_rate_last_60s": {"sensor_plugin": 0.1, "idle_plugin": 0.05},
                "last_status": dict(self._last_status_payload),
                "last_heartbeat_at": dict(self._last_heartbeat_at),
            }

    class DummyCore:
        def __init__(self) -> None:
            self.plugin_host = DummyPluginHost()
            self.audit_queue = DummyAuditQueue()
            self.storage = DummyStorage()

        async def start(self) -> None:
            return None

        async def stop(self) -> None:
            return None

    dummy_core = DummyCore()

    # monkeypatch o create_core usado pelo server para retornar nosso dummy_core
    import ui.server as server_module

    async def fake_create_core():
        return dummy_core

    monkeypatch.setattr(server_module, "create_core", fake_create_core)

    # cria o client FastAPI
    app = server_module.app
    client = TestClient(app)

    # auth via token
    headers = {"X-Admin-Token": "test-token"}
    monkeypatch.setenv("ADMIN_TOKEN", "test-token")

    # --- faz a requisição ---
    resp = client.get("/metrics", headers=headers)
    assert resp.status_code == 200

    data = resp.json()

    # --- valida ordem das chaves ---
    expected_order = [
        "active_plugins",
        "uptime_seconds",
        "queue_depth",
        "audit_write_failures",
        "events_total",
        "events_rate_last_60s",
        "last_status",
        "last_heartbeat_at",
        "audit_log_count",
    ]
    assert list(data.keys()) == expected_order, (
        f"Ordem incorreta. Esperado {expected_order}, recebi {list(data.keys())}"
    )

    # --- valida active_plugins ---
    assert data["active_plugins"] == 2

    # --- valida last_status enriquecido ---
    ls = data["last_status"]
    assert "sensor_plugin" in ls
    assert "source" in ls["sensor_plugin"]
    assert "payload" in ls["sensor_plugin"]
    assert "timestamp" in ls["sensor_plugin"]
    assert isinstance(ls["sensor_plugin"]["source"], str)
    assert isinstance(ls["sensor_plugin"]["payload"], dict)
    assert isinstance(ls["sensor_plugin"]["timestamp"], int)


