from __future__ import annotations

import asyncio


def test_cli_sensor_status_happy_path(monkeypatch):
    """Caso feliz: plugin presente e last_status com hp/mana/coords."""

    # --------- Dummies ---------
    class DummyPluginObj:
        def __init__(self, plugin_id: str, name: str):
            self.id = plugin_id
            self.name = name

    class DummyPluginHost:
        def __init__(self):
            self.plugins = {"p1": DummyPluginObj("p1", "screen_sensor_plugin")}

        def metrics_snapshot(self) -> dict:
            return {
                "last_status": {
                    "p1": {
                        "source": "screen_sensor_plugin",
                        "payload": {
                            "hp_percent": 80,
                            "mana_percent": 60,
                            "position": {"x": 1, "y": 2, "z": 3},
                        },
                        "timestamp": 1234567890,
                    }
                }
            }

    class DummyCore:
        def __init__(self):
            self.plugin_host = DummyPluginHost()

        async def start(self) -> None:
            return None

        async def stop(self) -> None:
            return None

    # --------- Monkeypatches ---------
    import ui.cli as cli_module

    async def fake_create_core(config=None):
        return DummyCore()

    async def fast_sleep(*args, **kwargs):
        return None

    captured: list[str] = []

    def fake_echo(msg, nl=True):
        captured.append(str(msg))

    monkeypatch.setattr(cli_module, "create_core", fake_create_core)
    monkeypatch.setattr(cli_module.asyncio, "sleep", fast_sleep)
    monkeypatch.setattr(cli_module.typer, "echo", fake_echo)

    # --------- Run command ---------
    cli_module.cmd_sensor_status(config=None)

    # --------- Assert output ---------
    assert any("HP: 80% | Mana: 60% | Pos: 1, 2, 3" in line for line in captured), captured


