"""Engine-only degraded responses must stay within the configured mode."""

from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

import test_aula_smart as stubs


class ModeTests(IsolatedAsyncioTestCase):
    async def test_school_snapshot_is_not_an_engine_only_fallback(self):
        stubs._install_ha_stubs()
        mod = stubs._load_submodule("coordinator")
        entry = SimpleNamespace(entry_id="fixture", options={}, data={"children": []})
        client = SimpleNamespace(async_health=AsyncMock(side_effect=mod.EngineConnectionError()))
        coord = mod.AulaSmartCoordinator(SimpleNamespace(), entry, client)
        coord._last_good = {"children": [{"name": "Fixture"}], "actions": [{"id": "stale"}]}
        with self.assertRaises(mod.UpdateFailed):
            await coord._async_update_data()

        coord._last_good = {"engine_only": True, "actions": []}
        degraded = await coord._async_update_data()
        self.assertTrue(degraded["engine_degraded"])
        self.assertEqual(degraded["actions"], [])
