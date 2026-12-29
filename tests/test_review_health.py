"""Malformed nested health data should enter normal outage handling."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

import test_aula_smart as stubs


class HealthTests(IsolatedAsyncioTestCase):
    async def test_wrong_nested_shapes(self):
        stubs._install_ha_stubs()
        mod = stubs._load_submodule("engine_client")
        client = mod.AulaLocalEngineClient(None, "http://localhost")
        for field in ("ocr", "onnxGate"):
            with self.subTest(field=field):
                client._request = AsyncMock(return_value={"ok": True, field: True})
                with self.assertRaises(mod.EngineConnectionError):
                    await client.async_health()
        client._request = AsyncMock(return_value={"ok": True})
        self.assertFalse((await client.async_health()).ocr_available)
