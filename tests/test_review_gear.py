"""Disabled gear rules remain disabled on the AI task route."""

from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

import test_aula_smart as stubs


class GearOptionsTests(IsolatedAsyncioTestCase):
    async def test_empty_gear_rules_reach_reconcile(self):
        stubs._install_ha_stubs()
        mod = stubs._load_submodule("ai_task")
        from homeassistant.config_entries import ConfigEntry

        entry = ConfigEntry("fixture", data={})
        reconcile = AsyncMock(return_value={"ok": True, "actions": []})
        coord = SimpleNamespace(
            client=SimpleNamespace(async_reconcile=reconcile),
            _opt=lambda key, default: [] if key == "enabled_gear_rules" else default,
        )
        entity = mod.AulaLocalAITaskEntity(coord, entry)
        task = SimpleNamespace(instructions="=== A ===\nUgeplan: <<<AULA Mandag 14/12 Idræt AULA>>>")
        await entity._async_generate_data(task, SimpleNamespace())
        self.assertEqual(reconcile.await_args.args[0]["children"][0]["enabledGearRules"], [])
