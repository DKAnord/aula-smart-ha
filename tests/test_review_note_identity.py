"""Equal school text and media may apply to different siblings."""

from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch

import test_aula_smart as stubs


class NoteIdentityTests(IsolatedAsyncioTestCase):
    async def test_service_note_replacement_is_scoped_to_child(self):
        stubs._install_ha_stubs()
        mod = stubs._load_submodule("__init__")
        services = SimpleNamespace(has_service=lambda *_: False)
        handlers = {}

        def register(domain, service, handler, **kwargs):
            handlers[service] = handler

        services.async_register = register
        hass = SimpleNamespace(data={}, services=services, async_add_executor_job=AsyncMock(
            return_value=("example.pdf", "example", "application/pdf", b"fixture")
        ))
        entry = SimpleNamespace(entry_id="fixture", options={}, data={})
        client = Mock()
        client.async_parse_text = AsyncMock(return_value={"ok": True})
        client.async_parse_document = AsyncMock(return_value={"actions": [{"title": "trip"}]})
        coord = mod.AulaSmartCoordinator(hass, entry, client)
        coord.async_force_refresh = AsyncMock()
        hass.data[mod.DOMAIN] = {"fixture": coord}
        with patch.object(mod, "async_register_admin_service", lambda h, *a, **kw: register(*a, **kw)):
            mod._register_services(hass)

        for service, fields in (("parse_text", {"text": "trip"}), ("parse_media", {"file_path": "example.pdf"})):
            with self.subTest(service=service):
                coord._notes = []
                for child in ("A", "B", "A"):
                    await handlers[service](SimpleNamespace(data={**fields, "save_as_note": True, "child": child}))
                self.assertEqual(sorted(n["child"] for n in coord._notes), ["A", "B"])
                for child in ("A", "B"):
                    await handlers[service](SimpleNamespace(data={
                        **fields, "save_as_note": True, "child": child, "note_id": "explicit",
                    }))
                self.assertEqual([n["child"] for n in coord._notes if n["id"] == "explicit"], ["B"])
