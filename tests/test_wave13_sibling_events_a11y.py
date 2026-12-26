"""Wave 13 regression tests: sibling event dedup, ONNX gate forwarding & To-Do UID guard."""

from __future__ import annotations

import asyncio
import base64
import tempfile
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

_TESTS_DIR = str(Path(__file__).resolve().parent)
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)
import test_aula_smart as base_tests


class TestWave13SiblingEventsAndGuards(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        base_tests._install_ha_stubs()
        cls.const_mod = base_tests._load_submodule("const")
        cls.ai_mod = base_tests._load_submodule("ai_task")
        cls.todo_mod = base_tests._load_submodule("todo")
        cls.ws_mod = base_tests._load_submodule("websocket_api")
        cls.coord_mod = base_tests._load_submodule("coordinator")
        cls.init_mod = base_tests._load_submodule("__init__")

    def test_build_event_list_preserves_same_day_sibling_events(self) -> None:
        """Two boys having the same event title on the same day must both appear."""
        actions = [
            {"date": "2026-09-14", "title": "Skolefoto", "child": "Emil", "type": "arrangement"},
            {"date": "2026-09-14", "title": "Skolefoto", "child": "Villads", "type": "arrangement"},
            {"date": "2026-09-14", "title": "Skolefoto", "child": "Anton", "type": "arrangement"},
            # Exact duplicate for the same child (case-insensitive) IS still deduplicated:
            {"date": "2026-09-14", "title": "skolefoto", "child": "emil", "type": "arrangement"},
        ]
        events = self.ai_mod._build_event_list(actions)
        self.assertEqual(len(events), 3)
        self.assertEqual([e["barn"] for e in events], ["Emil", "Villads", "Anton"])
        self.assertEqual([e["titel"] for e in events], ["Skolefoto", "Skolefoto", "Skolefoto"])

        shaped = self.ai_mod.shape_structured_response(
            {"events": list},
            actions=actions,
            husk=[],
            parent_tasks=[],
            today_iso="2026-09-14",
        )
        self.assertEqual(len(shaped["events"]), 3)

    def test_todo_delete_guards_oversized_and_duplicate_uids(self) -> None:
        """async_delete_todo_items skips >128-char, blank, and duplicate UIDs safely."""
        from homeassistant.config_entries import ConfigEntry

        entry = ConfigEntry("e_wave13_todo")
        coord = SimpleNamespace(
            completed_ids={},
            dismissed_ids={},
            data={"husk": [], "parentTasks": []},
            async_set_dismissed=AsyncMock(),
            async_set_completed=AsyncMock(),
        )
        fam_todo = self.todo_mod.AulaFamilyPackingTodo(coord, entry)
        oversized = "x" * (self.const_mod.MAX_ACTION_ID_LENGTH + 1)
        exact_max = "y" * self.const_mod.MAX_ACTION_ID_LENGTH

        asyncio.run(
            fam_todo.async_delete_todo_items(
                ["act_ok", "  ", oversized, "act_ok", exact_max]
            )
        )
        self.assertEqual(coord.async_set_dismissed.await_count, 2)
        coord.async_set_dismissed.assert_any_await("act_ok", True)
        coord.async_set_dismissed.assert_any_await(exact_max, True)

    def test_onnx_gate_forwarded_to_parse_services_and_ws_upload(self) -> None:
        """CONF_USE_ONNX_GATE is forwarded in parse_text, parse_media, and ws_parse_upload."""
        parse_text_calls: list[dict] = []
        parse_doc_calls: list[dict] = []

        class _Client:
            async def async_parse_text(self, payload: dict) -> dict:
                parse_text_calls.append(payload)
                return {"ok": True, "actions": []}

            async def async_parse_document(self, **kwargs) -> dict:
                parse_doc_calls.append(kwargs)
                return {"ok": True, "extraction": {}, "actions": []}

        class _ServiceRegistry:
            def __init__(self) -> None:
                self.handlers: dict[tuple[str, str], object] = {}

            def has_service(self, domain: str, service: str) -> bool:
                return (domain, service) in self.handlers

            def async_register(self, domain: str, service: str, handler, **_kw) -> None:
                self.handlers[(domain, service)] = handler

        class _Coord(self.coord_mod.AulaSmartCoordinator):
            def __init__(self) -> None:
                self.entry = SimpleNamespace(entry_id="e_onnx")
                self.client = _Client()

            def _opt(self, key: str, default=None):
                return True if key == TestWave13SiblingEventsAndGuards.const_mod.CONF_USE_ONNX_GATE else default

        coord = _Coord()

        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "slip.pdf"
            pdf_path.write_bytes(b"%PDF-1.4 test")

            hass = SimpleNamespace(
                data={self.const_mod.DOMAIN: {"e_onnx": coord}},
                services=_ServiceRegistry(),
                config=SimpleNamespace(is_allowed_path=lambda _p: True),
                async_add_executor_job=lambda fn, *args: asyncio.sleep(0, result=fn(*args)),
            )
            # Capture admin service registration too
            orig_admin = self.init_mod.async_register_admin_service
            self.init_mod.async_register_admin_service = (
                lambda h, dom, svc, handler, **_kw: h.services.async_register(dom, svc, handler)
            )
            try:
                self.init_mod._register_services(hass)
            finally:
                self.init_mod.async_register_admin_service = orig_admin

            text_handler = hass.services.handlers[(self.const_mod.DOMAIN, "parse_text")]
            media_handler = hass.services.handlers[(self.const_mod.DOMAIN, "parse_media")]

            asyncio.run(text_handler(SimpleNamespace(data={"text": "Husk madpakke"})))
            self.assertEqual(len(parse_text_calls), 1)
            self.assertIs(parse_text_calls[0]["useOnnxGate"], True)

            asyncio.run(media_handler(SimpleNamespace(data={"file_path": str(pdf_path)})))
            self.assertEqual(len(parse_doc_calls), 1)
            self.assertIs(parse_doc_calls[0]["use_onnx_gate"], True)

            sent_results: list[tuple[int, dict]] = []
            conn = SimpleNamespace(
                user=SimpleNamespace(id="u_onnx"),
                send_result=lambda mid, res: sent_results.append((mid, res)),
                send_error=lambda mid, code, msg: self.fail(f"Unexpected WS error {code}: {msg}"),
            )
            asyncio.run(
                self.ws_mod.ws_parse_upload(
                    hass,
                    conn,
                    {
                        "id": 99,
                        "type": "aula_smart/parse_upload",
                        "filename": "slip.pdf",
                        "mime_type": "application/pdf",
                        "content_base64": base64.b64encode(b"%PDF-1.4").decode("ascii"),
                    },
                )
            )
            self.assertEqual(len(sent_results), 1)
            self.assertEqual(len(parse_doc_calls), 2)
            self.assertIs(parse_doc_calls[1]["use_onnx_gate"], True)


if __name__ == "__main__":
    unittest.main()
