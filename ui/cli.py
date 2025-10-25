from __future__ import annotations

import asyncio
import json
import os
from typing import Optional

import typer

from bot.core import create_core


app = typer.Typer(help="Admin CLI for the bot core")


@app.command()
def start(config: Optional[str] = typer.Option(None, help="Path to config.toml")) -> None:
    async def _run() -> None:
        core = await create_core(config)
        await core.start()
        typer.echo("core started; Ctrl+C to stop")
        try:
            while True:
                await asyncio.sleep(1.0)
        except KeyboardInterrupt:
            await core.stop()

    asyncio.run(_run())


@app.command()
def stop() -> None:
    typer.echo("If running in foreground, press Ctrl+C to stop.")


@app.command("status")
def status_cmd(config: Optional[str] = typer.Option(None)) -> None:
    async def _run() -> None:
        core = await create_core(config)
        typer.echo(json.dumps(core.status(), indent=2))

    asyncio.run(_run())


@app.command("list-plugins")
def list_plugins(config: Optional[str] = typer.Option(None)) -> None:
    async def _run() -> None:
        core = await create_core(config)
        typer.echo(json.dumps({"plugins": list(core.plugin_host.plugins.keys())}, indent=2))

    asyncio.run(_run())


@app.command("load-plugin")
def load_plugin(path: str, config: Optional[str] = typer.Option(None)) -> None:
    async def _run() -> None:
        core = await create_core(config)
        await core.start()
        pid = await core.plugin_host.load_plugin(path)
        typer.echo(f"loaded: {pid}")
        await core.stop()

    asyncio.run(_run())


@app.command("unload-plugin")
def unload_plugin(plugin_id: str, config: Optional[str] = typer.Option(None)) -> None:
    async def _run() -> None:
        core = await create_core(config)
        await core.start()
        await core.plugin_host.unload_plugin(plugin_id)
        typer.echo("unloaded")
        await core.stop()

    asyncio.run(_run())


@app.command("tail-logs")
def tail_logs(log_file: str = typer.Option("logs/bot.log")) -> None:
    if not os.path.exists(log_file):
        typer.echo("log file not found")
        raise typer.Exit(code=1)
    try:
        with open(log_file, "r", encoding="utf-8") as f:
            f.seek(0, os.SEEK_END)
            while True:
                line = f.readline()
                if not line:
                    asyncio.run(asyncio.sleep(0.2))
                    continue
                typer.echo(line, nl=False)
    except KeyboardInterrupt:
        return


@app.command("sensor-status")
def cmd_sensor_status(config: Optional[str] = typer.Option(None)) -> None:
    async def _run() -> None:
        core = await create_core(config)
        await core.start()
        try:
            # Ensure screen sensor plugin is loaded
            desired_name = "screen_sensor_plugin"
            plugin_id = None
            for pid, proc in core.plugin_host.plugins.items():
                if getattr(proc, "name", "") == desired_name:
                    plugin_id = pid
                    break
            if plugin_id is None:
                path = "plugins/screen_sensor_plugin.py"
                try:
                    plugin_id = await core.plugin_host.load_plugin(path)
                except FileNotFoundError:
                    typer.echo("⚠️  Plugin 'screen_sensor_plugin' não encontrado.")
                    return

            # Wait briefly for a status tick
            await asyncio.sleep(1.5)

            snap = core.plugin_host.metrics_snapshot()
            last_status = snap.get("last_status", {})
            entry = last_status.get(plugin_id or "")
            payload = entry.get("payload") if isinstance(entry, dict) else None
            if isinstance(payload, dict):
                hp = payload.get("hp_percent")
                mana = payload.get("mana_percent")
                pos = payload.get("position") or {}
                x, y, z = pos.get("x"), pos.get("y"), pos.get("z")
                if hp is not None or mana is not None or (x is not None and y is not None and z is not None):
                    hp_txt = f"{int(hp)}%" if isinstance(hp, int) else "?"
                    mana_txt = f"{int(mana)}%" if isinstance(mana, int) else "?"
                    pos_txt = (
                        f"{int(x)}, {int(y)}, {int(z)}" if None not in (x, y, z) else "?, ?, ?"
                    )
                    typer.echo(f"HP: {hp_txt} | Mana: {mana_txt} | Pos: {pos_txt}")
                    return

            typer.echo("[!] Nenhum dado disponível do sensor.")
        finally:
            await core.stop()

    asyncio.run(_run())


def main() -> None:
    app()


if __name__ == "__main__":
    main()


