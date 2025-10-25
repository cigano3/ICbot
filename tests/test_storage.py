from __future__ import annotations

import pytest

from bot.storage import Storage


@pytest.mark.asyncio
async def test_plugin_state_persistence(tmp_path) -> None:
    db = tmp_path / "t.sqlite3"
    st = Storage(str(db))
    await st.init()
    await st.upsert_plugin_loaded("id1", "pname", "ppath")
    assert await st.count_active_plugins() == 1
    await st.set_plugin_unloaded("id1", "pname")
    assert await st.count_active_plugins() == 0


