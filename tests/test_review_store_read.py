"""Operational storage failures must stop the initial write path."""

from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

import test_aula_smart as stubs


class StoreReadTests(IsolatedAsyncioTestCase):
    async def test_unreadable_store_does_not_start_as_empty(self):
        stubs._install_ha_stubs()
        module = stubs._load_submodule("coordinator")
        from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError

        entry = SimpleNamespace(entry_id="fixture", options={}, data={})
        coord = module.AulaSmartCoordinator(SimpleNamespace(), entry, SimpleNamespace())
        coord._store.async_load = AsyncMock(side_effect=OSError("temporary read error"))
        coord._store.async_save = AsyncMock()
        with self.assertRaises(ConfigEntryNotReady) as ctx:
            await coord.async_load_storage()
        self.assertIsInstance(ctx.exception, HomeAssistantError)
        coord._store.async_save.assert_not_awaited()
