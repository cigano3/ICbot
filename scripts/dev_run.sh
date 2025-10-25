#!/usr/bin/env bash
set -euo pipefail

python -m venv .venv
source .venv/bin/activate || source .venv/Scripts/activate
pip install -U pip
pip install -r requirements.txt
pip install -e .

python - <<'PY'
from bot.core import create_core
import asyncio

async def main():
    core = await create_core()
    await core.start()
    print("Core started. Press Ctrl+C to exit.")
    try:
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        await core.stop()

asyncio.run(main())
PY


