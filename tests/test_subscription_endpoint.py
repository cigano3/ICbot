from __future__ import annotations

import time
from fastapi.testclient import TestClient


def test_subscription_with_and_without_key(monkeypatch):
    class DummyCore:
        def __init__(self, key: str) -> None:
            self.license_key = key

        def check_subscription_status(self) -> dict:
            active = bool(self.license_key)
            masked = (self.license_key[:4] + ("*" * max(0, len(self.license_key) - 4))) if active else ""
            return {"active": active, "masked_key": masked}

    import ui.server as server_module

    async def fake_create_core_with_key():
        return DummyCore("TESTE-12345")

    async def fake_create_core_without_key():
        return DummyCore("")

    app = server_module.app
    client = TestClient(app)
    headers = {"X-Admin-Token": "token"}
    monkeypatch.setenv("ADMIN_TOKEN", "token")

    # Case 1: with key
    monkeypatch.setattr(server_module, "create_core", fake_create_core_with_key)
    resp = client.get("/subscription", headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert set(data.keys()) == {"active", "masked_key", "timestamp"}
    assert data["active"] is True
    assert data["masked_key"].startswith("TEST") and "*" in data["masked_key"]

    # Case 2: without key
    monkeypatch.setattr(server_module, "create_core", fake_create_core_without_key)
    resp2 = client.get("/subscription", headers=headers)
    assert resp2.status_code == 200
    data2 = resp2.json()
    assert set(data2.keys()) == {"active", "masked_key", "timestamp"}
    assert data2["active"] is False
    assert data2["masked_key"] == ""


