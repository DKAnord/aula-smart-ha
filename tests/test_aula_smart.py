"""Unit & end-to-end contract tests for Aula Smart (Local)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date, datetime, timezone
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
import sys
import types
import unittest
from zoneinfo import ZoneInfo

import aiohttp
from aiohttp import web as aiohttp_web
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
COMP_DIR = REPO_ROOT / "custom_components" / "aula_smart"
ENGINE_ENTRY = (
    REPO_ROOT.parent / "aula-local-engine" / "aula_local_engine" / "dist" / "server.js"
)


def _install_ha_stubs() -> None:
    """Install minimal Home Assistant module stubs so tests run without full HA."""
    if "homeassistant" in sys.modules:
        return

    ha = types.ModuleType("homeassistant")
    ha_const = types.ModuleType("homeassistant.const")
    core = types.ModuleType("homeassistant.core")
    util = types.ModuleType("homeassistant.util")
    dt_mod = types.ModuleType("homeassistant.util.dt")
    comp = types.ModuleType("homeassistant.components")
    sensor_mod = types.ModuleType("homeassistant.components.sensor")
    bs_mod = types.ModuleType("homeassistant.components.binary_sensor")
    btn_mod = types.ModuleType("homeassistant.components.button")
    todo_mod = types.ModuleType("homeassistant.components.todo")
    cal_mod = types.ModuleType("homeassistant.components.calendar")
    ws_mod = types.ModuleType("homeassistant.components.websocket_api")
    cfg_entries = types.ModuleType("homeassistant.config_entries")
    helpers = types.ModuleType("homeassistant.helpers")
    dev_reg = types.ModuleType("homeassistant.helpers.device_registry")
    entity_mod = types.ModuleType("homeassistant.helpers.entity")
    ep_mod = types.ModuleType("homeassistant.helpers.entity_platform")
    uc_mod = types.ModuleType("homeassistant.helpers.update_coordinator")
    ev_mod = types.ModuleType("homeassistant.helpers.event")
    st_mod = types.ModuleType("homeassistant.helpers.storage")

    class Platform:
        SENSOR = "sensor"
        TODO = "todo"
        CALENDAR = "calendar"
        BINARY_SENSOR = "binary_sensor"
        BUTTON = "button"
        AI_TASK = "ai_task"

    ha_const.Platform = Platform

    class HomeAssistant:
        pass

    core.HomeAssistant = HomeAssistant
    core.CALLBACK_TYPE = object
    core.Event = object
    core.callback = lambda fn: fn

    local_tz = ZoneInfo("Europe/Copenhagen")

    def _parse_datetime(val: str) -> datetime | None:
        if not isinstance(val, str) or ("T" not in val and " " not in val):
            return None
        try:
            return datetime.fromisoformat(val.replace("Z", "+00:00"))
        except ValueError:
            return None

    dt_mod.now = lambda: datetime(2026, 12, 1, 17, 30, tzinfo=timezone.utc)
    dt_mod.parse_datetime = _parse_datetime
    dt_mod.as_local = lambda d: d.astimezone(local_tz) if d.tzinfo else d.replace(tzinfo=local_tz)
    dt_mod.start_of_local_day = lambda d=None: datetime(
        (d or dt_mod.now()).year,
        (d or dt_mod.now()).month,
        (d or dt_mod.now()).day,
        0,
        0,
        0,
        tzinfo=local_tz,
    )
    util.dt = dt_mod

    class SupportsResponse:
        NONE = "none"
        OPTIONAL = "optional"
        ONLY = "only"

    class ServiceCall:
        def __init__(self, domain: str = "", service: str = "", data: dict | None = None):
            self.domain = domain
            self.service = service
            self.data = data or {}

    core.SupportsResponse = SupportsResponse
    core.ServiceCall = ServiceCall

    class HomeAssistantError(Exception):
        pass

    class ConfigEntryNotReady(HomeAssistantError):
        pass

    exc_mod = types.ModuleType("homeassistant.exceptions")
    exc_mod.HomeAssistantError = HomeAssistantError
    exc_mod.ConfigEntryNotReady = ConfigEntryNotReady

    flow_mod = types.ModuleType("homeassistant.data_entry_flow")
    flow_mod.FlowResult = dict

    class AbortFlow(Exception):
        def __init__(self, reason: str):
            super().__init__(reason)
            self.reason = reason

    flow_mod.AbortFlow = AbortFlow

    http_mod = types.ModuleType("homeassistant.components.http")

    @dataclass
    class StaticPathConfig:
        url_path: str
        path: str
        cache_headers: bool = True

    class HomeAssistantView:
        url: str | None = None
        extra_urls: list[str] = []
        requires_auth = True
        cors_allowed = False
        max_body_size: int | None = None

        @staticmethod
        def json(result, status_code=200, headers=None):
            return aiohttp_web.json_response(
                result, status=int(status_code), headers=headers
            )

        def json_message(
            self, message, status_code=200, message_code=None, headers=None
        ):
            data = {"message": message}
            if message_code is not None:
                data["code"] = message_code
            return self.json(data, status_code, headers=headers)

    http_mod.KEY_HASS = "hass"
    http_mod.HomeAssistantView = HomeAssistantView
    http_mod.StaticPathConfig = StaticPathConfig

    class ConfigEntry:
        def __init__(
            self,
            entry_id: str = "e1",
            data=None,
            options=None,
            unique_id: str | None = None,
            title: str = "Aula Smart (Local)",
        ):
            self.entry_id = entry_id
            self.data = data or {}
            self.options = options or {}
            self.unique_id = unique_id
            self.title = title
            self._unload_callbacks = []
            self._update_listeners = []

        def async_on_unload(self, cb):
            self._unload_callbacks.append(cb)
            return cb

        def add_update_listener(self, cb):
            self._update_listeners.append(cb)
            return lambda: None

    class ConfigFlow:
        def __init_subclass__(cls, domain: str | None = None, **kwargs):
            super().__init_subclass__(**kwargs)
            cls.domain = domain

        def __init__(self):
            self.hass = None
            self.unique_id = None
            self._existing_unique_ids = set()
            self._current_entries = []
            self._reconfigure_entry = None

        async def async_set_unique_id(self, unique_id: str | None = None):
            self.unique_id = unique_id

        def _abort_if_unique_id_configured(self):
            if getattr(self, "unique_id", None) in getattr(self, "_existing_unique_ids", set()):
                raise AbortFlow("already_configured")

        def _get_reconfigure_entry(self):
            return getattr(self, "_reconfigure_entry", None)

        def _async_current_entries(self):
            return list(getattr(self, "_current_entries", []))

        def async_show_form(
            self,
            *,
            step_id: str,
            data_schema=None,
            errors=None,
            description_placeholders=None,
        ):
            return {
                "type": "form",
                "step_id": step_id,
                "data_schema": data_schema,
                "errors": errors or {},
                "description_placeholders": description_placeholders or {},
            }

        def async_create_entry(self, *, title: str, data: dict, options: dict | None = None):
            return {
                "type": "create_entry",
                "title": title,
                "data": data,
                "options": options or {},
            }

        def async_abort(self, *, reason: str):
            return {"type": "abort", "reason": reason}

        def async_update_reload_and_abort(
            self,
            entry,
            *,
            unique_id=None,
            title=None,
            data_updates=None,
            options=None,
        ):
            if unique_id is not None:
                entry.unique_id = unique_id
            if title is not None:
                entry.title = title
            if data_updates:
                entry.data = {**entry.data, **data_updates}
            if options is not None:
                entry.options = dict(options)
            return {
                "type": "abort",
                "reason": "reconfigure_successful",
                "entry": entry,
            }

    class OptionsFlow:
        config_entry = None

        def async_show_form(self, *, step_id: str, data_schema=None, errors=None):
            return {
                "type": "form",
                "step_id": step_id,
                "data_schema": data_schema,
                "errors": errors or {},
            }

        def async_create_entry(self, *, title: str, data: dict):
            return {"type": "create_entry", "title": title, "data": data}

    cfg_entries.ConfigEntry = ConfigEntry
    cfg_entries.ConfigFlow = ConfigFlow
    cfg_entries.OptionsFlow = OptionsFlow

    selector_mod = types.ModuleType("homeassistant.helpers.selector")
    selector_mod.EntitySelector = lambda cfg=None: ("EntitySelector", cfg)
    selector_mod.EntitySelectorConfig = lambda **kw: kw
    selector_mod.NumberSelector = lambda cfg=None: ("NumberSelector", cfg)
    selector_mod.NumberSelectorConfig = lambda **kw: kw
    selector_mod.NumberSelectorMode = types.SimpleNamespace(BOX="box", SLIDER="slider")
    selector_mod.SelectSelector = lambda cfg=None: ("SelectSelector", cfg)
    selector_mod.SelectSelectorConfig = lambda **kw: kw
    selector_mod.SelectOptionDict = lambda **kw: kw
    selector_mod.SelectSelectorMode = types.SimpleNamespace(LIST="list", DROPDOWN="dropdown")

    aiohttp_mod = types.ModuleType("homeassistant.helpers.aiohttp_client")
    aiohttp_mod.async_get_clientsession = lambda hass: getattr(hass, "_session", object())

    cv_mod = types.ModuleType("homeassistant.helpers.config_validation")
    cv_mod.string = str
    cv_mod.boolean = bool
    cv_mod.config_entry_only_config_schema = lambda domain: (lambda cfg: cfg)

    svc_mod = types.ModuleType("homeassistant.helpers.service")

    def _register_admin_service(hass, domain, service, handler, schema=None, supports_response=None):
        hass.services.async_register(
            domain,
            service,
            handler,
            schema=schema,
            supports_response=supports_response,
            admin_only=True,
        )

    svc_mod.async_register_admin_service = _register_admin_service
    helpers.selector = selector_mod
    helpers.config_validation = cv_mod
    helpers.aiohttp_client = aiohttp_mod
    helpers.service = svc_mod

    class SensorEntity:
        pass

    sensor_mod.SensorEntity = SensorEntity

    class BinarySensorEntity:
        pass

    bs_mod.BinarySensorEntity = BinarySensorEntity

    class ButtonEntity:
        pass

    btn_mod.ButtonEntity = ButtonEntity

    class TodoItemStatus:
        NEEDS_ACTION = "needs_action"
        COMPLETED = "completed"

    class TodoListEntityFeature:
        UPDATE_TODO_ITEM = 1
        DELETE_TODO_ITEM = 2

    @dataclass
    class TodoItem:
        uid: str | None = None
        summary: str | None = None
        status: str | None = None
        due: date | None = None
        description: str | None = None

    class TodoListEntity:
        pass

    todo_mod.TodoItem = TodoItem
    todo_mod.TodoItemStatus = TodoItemStatus
    todo_mod.TodoListEntity = TodoListEntity
    todo_mod.TodoListEntityFeature = TodoListEntityFeature

    @dataclass
    class CalendarEvent:
        start: date | datetime
        end: date | datetime
        summary: str
        description: str | None = None
        location: str | None = None
        uid: str | None = None

    class CalendarEntity:
        pass

    cal_mod.CalendarEntity = CalendarEntity
    cal_mod.CalendarEvent = CalendarEvent

    ai_task_mod = types.ModuleType("homeassistant.components.ai_task")
    conv_mod = types.ModuleType("homeassistant.components.conversation")

    class AITaskEntityFeature:
        GENERATE_DATA = 1
        SUPPORT_ATTACHMENTS = 2

    class _BaseStubEntity:
        @property
        def available(self) -> bool:
            return True

        async def async_added_to_hass(self) -> None:
            self._base_entity_added = True

    class AITaskEntity(_BaseStubEntity):
        entity_id = "ai_task.aula_smart_local_lokal_skole_parser"

    @dataclass
    class GenDataTask:
        name: str = ""
        instructions: str = ""
        structure: Any = None
        attachments: Any = None

    @dataclass
    class GenDataTaskResult:
        conversation_id: str = ""
        data: Any = None

    ai_task_mod.AITaskEntity = AITaskEntity
    ai_task_mod.AITaskEntityFeature = AITaskEntityFeature
    ai_task_mod.GenDataTask = GenDataTask
    ai_task_mod.GenDataTaskResult = GenDataTaskResult

    @dataclass
    class AssistantContent:
        agent_id: str = ""
        content: str = ""

    class ChatLog:
        def __init__(self, conversation_id: str = "conv-1", content=None):
            self.conversation_id = conversation_id
            self.content = list(content or [])

        def async_add_assistant_content_without_tools(self, msg):
            self.content.append(msg)

    conv_mod.AssistantContent = AssistantContent
    conv_mod.ChatLog = ChatLog
    comp.ai_task = ai_task_mod
    comp.conversation = conv_mod

    class DeviceEntryType:
        SERVICE = "service"

    class DeviceInfo(dict):
        pass

    dev_reg.DeviceEntryType = DeviceEntryType
    dev_reg.DeviceInfo = DeviceInfo

    class EntityCategory:
        DIAGNOSTIC = "diagnostic"

    entity_mod.EntityCategory = EntityCategory
    ep_mod.AddEntitiesCallback = object

    class CoordinatorEntity(_BaseStubEntity):
        def __class_getitem__(cls, _item):
            return cls

        def __init__(self, coordinator):
            self.coordinator = coordinator

        @property
        def available(self) -> bool:
            return bool(getattr(self.coordinator, "last_update_success", True))

        async def async_added_to_hass(self) -> None:
            self._coordinator_listener_added = True
            await super().async_added_to_hass()

    class DataUpdateCoordinator:
        def __class_getitem__(cls, _item):
            return cls

        def __init__(self, hass, logger, name="", update_interval=None):
            self.hass = hass
            self.data = {}

        def async_update_listeners(self):
            pass

        async def async_refresh(self):
            self.data = await self._async_update_data()
            self.async_update_listeners()

        async def async_config_entry_first_refresh(self):
            await self.async_refresh()

        async def async_request_refresh(self):
            await self.async_refresh()

    class ActiveConnection:
        pass

    def _ws_cmd(schema):
        def _dec(fn):
            fn._ws_schema = schema
            return fn
        return _dec

    def _ws_register(hass, handler):
        getattr(hass, "_ws_commands", []).append(handler)

    ws_mod.ActiveConnection = ActiveConnection
    ws_mod.websocket_command = _ws_cmd
    ws_mod.async_response = lambda fn: fn
    ws_mod.async_register_command = _ws_register
    comp.websocket_api = ws_mod

    if "voluptuous" not in sys.modules:
        try:
            import voluptuous  # noqa: F401
        except ImportError:
            vol_mod = types.ModuleType("voluptuous")
            vol_mod.Required = lambda k, default=None: k
            vol_mod.Optional = lambda k, default=None: k
            vol_mod.Any = lambda *args: args
            vol_mod.All = lambda *args: args
            vol_mod.Length = lambda min=None, max=None: ("Length", min, max)
            vol_mod.In = lambda vals: vals
            vol_mod.Schema = lambda s: s
            sys.modules["voluptuous"] = vol_mod

    class UpdateFailed(Exception):
        pass

    uc_mod.CoordinatorEntity = CoordinatorEntity
    uc_mod.DataUpdateCoordinator = DataUpdateCoordinator
    uc_mod.UpdateFailed = UpdateFailed

    ev_mod.async_call_later = lambda *a, **kw: (lambda: None)
    ev_mod.async_track_state_change_event = lambda *a, **kw: (lambda: None)

    class Store:
        def __class_getitem__(cls, _item):
            return cls

        def __init__(self, *a, **kw):
            self._data = None

        async def async_load(self):
            return self._data

        async def async_save(self, data):
            self._data = data

    st_mod.Store = Store

    for name, mod in [
        ("homeassistant", ha),
        ("homeassistant.const", ha_const),
        ("homeassistant.core", core),
        ("homeassistant.util", util),
        ("homeassistant.util.dt", dt_mod),
        ("homeassistant.components", comp),
        ("homeassistant.components.sensor", sensor_mod),
        ("homeassistant.components.binary_sensor", bs_mod),
        ("homeassistant.components.button", btn_mod),
        ("homeassistant.components.todo", todo_mod),
        ("homeassistant.components.calendar", cal_mod),
        ("homeassistant.components.ai_task", ai_task_mod),
        ("homeassistant.components.conversation", conv_mod),
        ("homeassistant.components.websocket_api", ws_mod),
        ("homeassistant.components.http", http_mod),
        ("homeassistant.config_entries", cfg_entries),
        ("homeassistant.data_entry_flow", flow_mod),
        ("homeassistant.exceptions", exc_mod),
        ("homeassistant.helpers", helpers),
        ("homeassistant.helpers.aiohttp_client", aiohttp_mod),
        ("homeassistant.helpers.config_validation", cv_mod),
        ("homeassistant.helpers.device_registry", dev_reg),
        ("homeassistant.helpers.entity", entity_mod),
        ("homeassistant.helpers.entity_platform", ep_mod),
        ("homeassistant.helpers.selector", selector_mod),
        ("homeassistant.helpers.service", svc_mod),
        ("homeassistant.helpers.update_coordinator", uc_mod),
        ("homeassistant.helpers.event", ev_mod),
        ("homeassistant.helpers.storage", st_mod),
    ]:
        sys.modules[name] = mod


def _load_submodule(name: str):
    """Load a module inside custom_components.aula_smart cleanly."""
    if "custom_components" not in sys.modules:
        pkg1 = types.ModuleType("custom_components")
        pkg1.__path__ = [str(REPO_ROOT / "custom_components")]
        sys.modules["custom_components"] = pkg1
    if "custom_components.aula_smart" not in sys.modules:
        pkg2 = types.ModuleType("custom_components.aula_smart")
        pkg2.__path__ = [str(COMP_DIR)]
        sys.modules["custom_components.aula_smart"] = pkg2
    full = f"custom_components.aula_smart.{name}"
    if full in sys.modules:
        return sys.modules[full]
    spec = importlib.util.spec_from_file_location(full, COMP_DIR / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[full] = mod
    spec.loader.exec_module(mod)
    return mod


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


async def _post_multipart(
    view,
    *,
    fields: dict[str, str] | None = None,
    file_bytes: bytes | None = None,
    filename: str = "seddel.pdf",
    file_mime: str = "application/pdf",
    raw_body: bytes | None = None,
    headers: dict[str, str] | None = None,
    hass_user: object | None = None,
) -> tuple[int, dict]:
    """POST a real HTTP multipart payload against an AulaSmartParseUploadView."""
    app = aiohttp_web.Application(client_max_size=16 * 1024 * 1024)
    if hass_user is not None:
        @aiohttp_web.middleware
        async def _attach_user(req, handler):
            req["hass_user"] = hass_user
            return await handler(req)

        app.middlewares.append(_attach_user)
    app.router.add_post(view.url, view.post)
    runner = aiohttp_web.AppRunner(app)
    await runner.setup()
    site = aiohttp_web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    try:
        port = site._server.sockets[0].getsockname()[1]
        url = f"http://127.0.0.1:{port}{view.url}"
        async with aiohttp.ClientSession() as session:
            if raw_body is not None:
                data = raw_body
            else:
                form = aiohttp.FormData()
                for k, v in (fields or {}).items():
                    form.add_field(k, v)
                if file_bytes is not None:
                    form.add_field(
                        "file",
                        file_bytes,
                        filename=filename,
                        content_type=file_mime,
                    )
                data = form
            async with session.post(url, data=data, headers=headers) as resp:
                return resp.status, await resp.json()
    finally:
        await runner.cleanup()


class TestMetadataAndBlueprints(unittest.TestCase):
    def test_manifests_and_translations_are_valid_json(self) -> None:
        manifest = json.loads((COMP_DIR / "manifest.json").read_text("utf-8"))
        self.assertEqual(manifest["domain"], "aula_smart")
        self.assertEqual(manifest["requirements"], [])
        self.assertTrue(manifest["config_flow"])

        hacs = json.loads((REPO_ROOT / "hacs.json").read_text("utf-8"))
        self.assertIn("name", hacs)

        for p in [
            COMP_DIR / "strings.json",
            COMP_DIR / "translations" / "da.json",
            COMP_DIR / "translations" / "en.json",
        ]:
            parsed = json.loads(p.read_text("utf-8"))
            self.assertIn("config", parsed)
            self.assertIn("options", parsed)

    def test_services_and_blueprints_are_valid_yaml(self) -> None:
        services = yaml.safe_load((COMP_DIR / "services.yaml").read_text("utf-8"))
        self.assertIn("refresh", services)
        self.assertIn("parse_text", services)
        self.assertIn("parse_media", services)

        class _InputRef(str):
            pass

        class _BlueprintLoader(yaml.SafeLoader):
            pass

        _BlueprintLoader.add_constructor(
            "!input", lambda loader, node: _InputRef(loader.construct_scalar(node))
        )

        bp_dir = REPO_ROOT / "blueprints" / "automation" / "aula_smart"
        bps = sorted(bp_dir.glob("*.yaml"))
        self.assertEqual(len(bps), 6)
        for bp in bps:
            doc = yaml.load(bp.read_text("utf-8"), Loader=_BlueprintLoader)
            self.assertEqual(doc["blueprint"]["domain"], "automation")
            declared_inputs = set((doc["blueprint"].get("input") or {}).keys())
            referenced_inputs: set[str] = set()

            def _collect_refs(node):
                if isinstance(node, _InputRef):
                    referenced_inputs.add(str(node))
                elif isinstance(node, dict):
                    for v in node.values():
                        _collect_refs(v)
                elif isinstance(node, list):
                    for v in node:
                        _collect_refs(v)

            _collect_refs(doc)
            self.assertTrue(
                referenced_inputs.issubset(declared_inputs),
                f"{bp.name} references undeclared !input keys: {referenced_inputs - declared_inputs}",
            )

        # Validate all 5 dashboard templates parse cleanly and use modern heading + perform-action
        dash_dir = REPO_ROOT / "dashboards"
        dashes = sorted(dash_dir.glob("*.yaml"))
        self.assertEqual(len(dashes), 5)
        for dash in dashes:
            doc = yaml.safe_load(dash.read_text("utf-8"))
            self.assertIsInstance(doc, dict)

            def _check_dash(node):
                if isinstance(node, dict):
                    if node.get("type") == "grid":
                        self.assertNotIn("title", node, f"Deprecated grid title in {dash.name}")
                    if node.get("type") == "tile" and node.get("entity") == "button.aula_smart_local_opdater_nu":
                        ta = node.get("tap_action") or {}
                        self.assertEqual(ta.get("action"), "perform-action", f"Tile refresh tap_action in {dash.name}")
                        self.assertEqual(ta.get("perform_action"), "button.press", f"Tile refresh perform_action in {dash.name}")
                    for v in node.values():
                        _check_dash(v)
                elif isinstance(node, list):
                    for v in node:
                        _check_dash(v)

            _check_dash(doc)


class TestCollectorAndEntities(unittest.TestCase):
    def setUp(self) -> None:
        _install_ha_stubs()
        self.const_mod = _load_submodule("const")
        self.collector = _load_submodule("aula_collector")
        self.coordinator_mod = _load_submodule("coordinator")
        self.sensor_mod = _load_submodule("sensor")
        self.bs_mod = _load_submodule("binary_sensor")
        self.btn_mod = _load_submodule("button")
        self.todo_mod = _load_submodule("todo")
        self.cal_mod = _load_submodule("calendar")

    def test_platforms_include_binary_sensor_and_button(self) -> None:
        manifest = json.loads((COMP_DIR / "manifest.json").read_text("utf-8"))
        self.assertEqual(self.const_mod.VERSION, "0.6.8")
        self.assertEqual(manifest["version"], self.const_mod.VERSION)
        for platform in ("sensor", "todo", "calendar", "binary_sensor", "button"):
            self.assertIn(platform, self.const_mod.PLATFORMS)

    def test_discover_aula_children_and_filter_noise(self) -> None:
        @dataclass
        class FakeState:
            entity_id: str
            state: str
            attributes: dict

        class FakeStates:
            def __init__(self, states):
                self._states = states

            def async_all(self, domain):
                return [s for s in self._states if s.entity_id.startswith(f"{domain}.")]

            def get(self, eid):
                return next((s for s in self._states if s.entity_id == eid), None)

        class FakeHass:
            states = FakeStates(
                [
                    FakeState(
                        "sensor.nord_skole_emil",
                        "7",
                        {
                            "friendly_name": "Nord Skole Emil",
                            "ugeplan": "<h3>Mandag 30/11</h3><p>Dansk og matematik. Husk madpakke og drikkedunk.</p>",
                            "checkInTime": "08:00",
                        },
                    ),
                    FakeState(
                        "sensor.skovbo_alma",
                        "Kommet/Til stede",
                        {
                            "friendly_name": "Skovbo Alma",
                            "ugeplan": "<p>Ingen ugeplan tilgængelig</p>",
                            "ugeplan_next": "<div>&nbsp;</div>" * 8,
                            "checkInTime": "07:55",
                        },
                    ),
                    FakeState(
                        "sensor.unrelated_temp",
                        "21.3",
                        {"friendly_name": "Stue temp"},
                    ),
                    FakeState("calendar.emil_efternavn", "off", {}),
                    FakeState("calendar.ugeplan_emil", "off", {}),
                    FakeState("calendar.skoleskema_emil_efternavn", "off", {}),
                    FakeState("calendar.samtaler_emil", "off", {}),
                ]
            )

        found = self.collector.discover_aula_children(FakeHass())
        self.assertEqual(len(found), 2)
        emil = next(c for c in found if c["name"] == "Emil")
        alma = next(c for c in found if c["name"] == "Alma")
        self.assertEqual(emil["institution_type"], "school")
        self.assertEqual(emil["calendar_entity_id"], "calendar.skoleskema_emil_efternavn")
        self.assertEqual(alma["institution_type"], "kindergarten")

    def test_todo_and_calendar_entities_map_actions_cleanly(self) -> None:
        class FakeCoord:
            def __init__(self):
                self.completed_ids = {"a1": "2026-12-01"}
                self.toggled = []
                self.data = {
                    "today": "2026-12-01",
                    "parserVersion": "0.3.2",
                    "updated": "2026-12-01T17:30:00Z",
                    "children": [
                        {"name": "Emil", "showTomorrow": True, "flipReason": "evening"}
                    ],
                    "husk": [
                        {
                            "id": "a1",
                            "child": "Emil",
                            "date": "2026-12-02",
                            "deadline": None,
                            "type": "husk",
                            "stream": "kid_packing",
                            "completionKind": "pakket",
                            "title": "Husk idrætstøj",
                            "quote": "Idræt onsdag.",
                        }
                    ],
                    "parentTasks": [
                        {
                            "id": "p1",
                            "child": "Emil",
                            "date": None,
                            "deadline": "2026-12-04",
                            "type": "betaling",
                            "stream": "parent_task",
                            "completionKind": "udfoert",
                            "title": "Betal 50 kr. til klassekasse",
                            "mobilePayBox": "1234AB",
                            "amountDkk": 50,
                            "quote": "Indbetal 50 kr. senest 4/12.",
                        }
                    ],
                    "actions": [
                        {
                            "id": "p1",
                            "child": "Emil",
                            "date": None,
                            "deadline": "2026-12-04",
                            "type": "betaling",
                            "title": "Betal 50 kr. til klassekasse",
                        }
                    ],
                }

            async def async_set_completed(self, aid: str, completed: bool):
                self.toggled.append((aid, completed))

        entry = sys.modules["homeassistant.config_entries"].ConfigEntry("e1")
        coord = FakeCoord()

        husk_sensor = self.sensor_mod.AulaFamilyHuskSensor(coord, entry)
        self.assertEqual(husk_sensor.native_value, 1)
        self.assertEqual(husk_sensor.extra_state_attributes["active_day"], "2026-12-02")

        todo_pack = self.todo_mod.AulaChildPackingTodo(coord, entry, "Emil")
        items = todo_pack.todo_items
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].status, "completed")

        todo_parent = self.todo_mod.AulaParentTasksTodo(coord, entry)
        pitems = todo_parent.todo_items
        self.assertEqual(len(pitems), 1)
        self.assertEqual(pitems[0].due, date(2026, 12, 4))
        self.assertIn("1234AB", pitems[0].description or "")

        cal = self.cal_mod.AulaSmartCalendar(coord, entry)
        evs = asyncio.run(
            cal.async_get_events(
                None,
                datetime(2026, 12, 1, tzinfo=timezone.utc),
                datetime(2026, 12, 10, tzinfo=timezone.utc),
            )
        )
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0].start, date(2026, 12, 4))

    def test_diagnostics_exposes_only_counts_and_zero_pii(self) -> None:
        diag_mod = _load_submodule("diagnostics")
        entry = sys.modules["homeassistant.config_entries"].ConfigEntry(
            "e1",
            data={
                "children": [
                    {
                        "name": "SecretChildName",
                        "sensor_entity_id": "sensor.secret_school_child",
                        "calendar_entity_id": "calendar.skoleskema_child",
                        "institution_type": "school",
                    }
                ]
            },
            options={"evening_flip_hour": 16, "enable_posts_messages": True},
        )

        class FakeCoord:
            completed_ids = {"a1": "2026-12-01"}
            data = {
                "parserVersion": "0.3.2",
                "elapsedMs": 42,
                "actions": [{"id": "a1", "title": "SecretTitle", "child": "SecretChildName"}],
                "husk": [{"id": "a1", "title": "SecretTitle"}],
                "parentTasks": [],
                "postSummaries": [{"id": "p1", "title": "SecretPost", "relevant": True}],
            }

        class FakeHass:
            data = {"aula_smart": {"e1": FakeCoord()}}

        diag = asyncio.run(
            diag_mod.async_get_config_entry_diagnostics(FakeHass(), entry)
        )
        dumped = json.dumps(diag)
        self.assertNotIn("SecretChildName", dumped)
        self.assertNotIn("SecretTitle", dumped)
        self.assertNotIn("SecretPost", dumped)
        self.assertNotIn("sensor.secret_school_child", dumped)
        self.assertEqual(diag["counts"]["husk_count"], 1)
        self.assertEqual(diag["counts"]["posts_relevant"], 1)
        self.assertEqual(diag["children_summary"]["count"], 1)

    def test_multi_child_discovery_status_and_lessons_1_to_4_children(self) -> None:
        @dataclass
        class FakeState:
            entity_id: str
            state: str
            attributes: dict

        class FakeStates:
            def __init__(self, states):
                self._states = states

            def async_all(self, domain):
                return [s for s in self._states if s.entity_id.startswith(f"{domain}.")]

            def get(self, eid):
                return next((s for s in self._states if s.entity_id == eid), None)

        class FakeServices:
            def __init__(self, cal_events):
                self._cal_events = cal_events

            def has_service(self, _domain, _service):
                return False

            async def async_call(self, domain, service, data, **_kw):
                if domain == "calendar" and service == "get_events":
                    eid = data["entity_id"]
                    return {eid: {"events": self._cal_events.get(eid, [])}}
                return {}

        long_comment = "A" * 110
        child_specs = [
            (
                "Emil",
                "sensor.nord_skole_emil",
                "calendar.skoleskema_emil",
                "7",
                {
                    "friendly_name": "Nord Skole Emil",
                    "ugeplan": "<h3>Onsdag 2/12</h3><p>Husk idrætstøj og drikkedunk.</p>",
                    "checkInTime": "08:02",
                    "checkOutTime": "n/a",
                    "entryTime": "08:00",
                    "exitTime": "15:30",
                    "exitWith": "Far",
                    "location": "SFO Nord",
                    "comment": long_comment,
                },
            ),
            (
                "Alma",
                "sensor.skovbo_alma",
                "calendar.skoleskema_alma",
                "Kommet/Til stede",
                {
                    "friendly_name": "Skovbo Alma",
                    "checkInTime": "07:50",
                    "exitTime": "15:00",
                    "location": "Rød stue",
                    "comment": "Skovtur efter frokost",
                },
            ),
            (
                "Noah",
                "sensor.nord_skole_noah",
                "calendar.skoleskema_noah",
                "Hentet",
                {
                    "friendly_name": "Nord Skole Noah",
                    "ugeplan": "<h3>Torsdag 3/12</h3><p>Husk biblioteksbøger i tasken.</p>",
                    "checkInTime": "07:58",
                    "checkOutTime": "14:40",
                    "exitWith": "Mor",
                },
            ),
            (
                "Freja",
                "sensor.solstuen_freja",
                "",
                "Kommet/Til stede",
                {
                    "friendly_name": "Solstuen Freja",
                    "checkInTime": "08:10",
                    "entryTime": "08:15",
                    "exitTime": "15:15",
                    "location": "Vuggestuen",
                },
            ),
        ]

        emil_events = [
            {
                "summary": "Generelt om ugen",
                "start": "2026-12-01",
                "end": "2026-12-02",
            },
            {
                "summary": "Idræt",
                "start": "2026-12-01T10:00:00+01:00",
                "end": "2026-12-01T11:30:00+01:00",
                "location": "Hal 1",
            },
            {
                "summary": "Dansk",
                "start": "2026-12-01T08:15:00+01:00",
                "end": "2026-12-01T09:45:00+01:00",
                "location": "Lokale 12",
            },
        ] + [
            {
                "summary": f"Fag {idx:02d}",
                "start": f"2026-12-02T{8 + idx // 2:02d}:{(idx % 2) * 30:02d}:00+01:00",
                "end": f"2026-12-02T{8 + idx // 2:02d}:{(idx % 2) * 30 + 25:02d}:00+01:00",
                "location": f"Rum {idx}",
            }
            for idx in range(12)
        ]

        for count in (1, 2, 3, 4):
            subset = child_specs[:count]
            states_list = []
            cal_map = {}
            for _name, sensor_id, cal_id, st_val, attrs in subset:
                states_list.append(FakeState(sensor_id, st_val, attrs))
                if cal_id:
                    states_list.append(FakeState(cal_id, "off", {}))
                    cal_map[cal_id] = emil_events if cal_id.endswith("emil") else []

            class FakeHass:
                states = FakeStates(states_list)
                services = FakeServices(cal_map)
                data = {}

            hass = FakeHass()
            found = self.collector.discover_aula_children(hass)
            self.assertEqual(len(found), count)

            payload, snapshot = asyncio.run(
                self.collector.async_collect_reconcile_and_snapshot(
                    hass,
                    children_cfg=found,
                    enabled_gear_rules=["idraet"],
                    evening_flip_hour=16,
                    enable_posts_messages=False,
                    use_onnx_gate=False,
                    notes=[],
                )
            )
            self.assertEqual(len(payload["children"]), count)
            self.assertEqual(len(snapshot["children_status"]), count)

            emil_st = next(s for s in snapshot["children_status"] if s["name"] == "Emil")
            self.assertEqual(emil_st["presence_state"], "SFO")
            self.assertEqual(emil_st["check_in"], "08:02")
            self.assertIsNone(emil_st["check_out"])
            self.assertEqual(emil_st["expected_in"], "08:00")
            self.assertEqual(emil_st["expected_out"], "15:30")
            self.assertNotIn("picked_up_by", emil_st)
            self.assertEqual(emil_st["picked_up_short"], "Far")
            self.assertEqual(emil_st["location"], "SFO Nord")
            self.assertLessEqual(len(emil_st["comment"]), 80)

            today_ls = snapshot["today_lessons"]["Emil"]
            self.assertEqual([l["subject"] for l in today_ls], ["Dansk", "Idræt"])
            self.assertEqual(today_ls[0]["start"], "08:15")
            self.assertEqual(today_ls[0]["end"], "09:45")
            self.assertEqual(today_ls[0]["note"], "Lokale 12")
            self.assertEqual(len(snapshot["tomorrow_lessons"]["Emil"]), 10)

    def test_sensor_exposes_merged_status_lessons_and_stays_under_recorder_budget(
        self,
    ) -> None:
        entry = sys.modules["homeassistant.config_entries"].ConfigEntry("e1")
        children = ["Emil", "Alma", "Noah", "Freja"]

        class HeavyCoord:
            completed_ids = {}
            data = {
                "today": "2026-12-01",
                "parserVersion": "0.3.2",
                "updated": "2026-12-01T17:30:00Z",
                "children": [
                    {"name": name, "showTomorrow": True, "flipReason": "evening"}
                    for name in children
                ],
                "children_status": [
                    {
                        "name": name,
                        "institution_type": "school",
                        "presence_state": "SFO",
                        "check_in": "08:00",
                        "check_out": None,
                        "expected_in": "08:00",
                        "expected_out": "15:30",
                        "picked_up_by": "Far",
                        "location": "SFO Nord",
                        "comment": "Kort note",
                    }
                    for name in children
                ],
                "today_lessons": {
                    name: [
                        {
                            "subject": f"Fag {idx} for {name}",
                            "start": f"{8 + idx // 2:02d}:00",
                            "end": f"{8 + idx // 2:02d}:45",
                            "note": f"Bygning A lokale {idx} med ekstra info",
                        }
                        for idx in range(10)
                    ]
                    for name in children
                },
                "tomorrow_lessons": {
                    name: [
                        {
                            "subject": f"I morgen {idx} for {name}",
                            "start": f"{8 + idx // 2:02d}:00",
                            "end": f"{8 + idx // 2:02d}:45",
                            "note": f"Hal {idx} ved idrætscenteret",
                        }
                        for idx in range(10)
                    ]
                    for name in children
                },
                "husk": [
                    {
                        "id": f"h{idx}",
                        "child": children[idx % 4],
                        "date": "2026-12-02",
                        "title": f"Husk udstyr nummer {idx} til skoledagen",
                        "quote": "Længere kildecitat fra ugeplanen " * 5,
                    }
                    for idx in range(24)
                ],
            }

        family_sensor = self.sensor_mod.AulaFamilyHuskSensor(HeavyCoord(), entry)
        f_attrs = family_sensor.extra_state_attributes
        self.assertEqual(len(f_attrs["children_status"]), 4)
        self.assertTrue(f_attrs["children_status"][0]["show_tomorrow"])
        self.assertEqual(f_attrs["children_status"][0]["flip_reason"], "evening")
        # Under 14KB Recorder budget, redundant today_lessons/tomorrow_lessons are dropped
        # before trimming active_lessons or 4-child items.
        self.assertEqual(len(f_attrs["items"]), 24)
        self.assertEqual({item["child"] for item in f_attrs["items"]}, set(children))
        for child_name in children:
            self.assertIn(child_name, f_attrs["active_lessons"])
            self.assertEqual(len(f_attrs["active_lessons"][child_name]), 10)
        f_bytes = len(json.dumps(f_attrs, ensure_ascii=False).encode("utf-8"))
        self.assertLess(f_bytes, 14336)

        child_sensor = self.sensor_mod.AulaChildHuskSensor(HeavyCoord(), entry, "Emil")
        c_attrs = child_sensor.extra_state_attributes
        self.assertEqual(len(c_attrs["children_status"]), 1)
        self.assertEqual(c_attrs["children_status"][0]["presence_state"], "SFO")
        self.assertTrue(c_attrs["children_status"][0]["show_tomorrow"])
        self.assertIsInstance(c_attrs["today_lessons"], list)
        self.assertIsInstance(c_attrs["tomorrow_lessons"], list)
        c_bytes = len(json.dumps(c_attrs, ensure_ascii=False).encode("utf-8"))
        self.assertLess(c_bytes, 14336)

    def test_school_bag_ready_binary_sensor_transitions(self) -> None:
        entry = sys.modules["homeassistant.config_entries"].ConfigEntry("e1")

        class FakeCoord:
            def __init__(self, husk_items):
                self.completed_ids = {}
                self.data = {
                    "today": "2026-12-01",
                    "children": [
                        {"name": "Emil", "showTomorrow": True, "flipReason": "evening"}
                    ],
                    "husk": husk_items,
                }

        # 0 active-day items -> ready (True, 100%)
        empty_coord = FakeCoord([])
        bs_empty = self.bs_mod.AulaSchoolBagReadyBinarySensor(empty_coord, entry)
        self.assertEqual(bs_empty._attr_name, "Klar til skole")
        self.assertEqual(bs_empty._attr_icon, "mdi:bag-checked")
        self.assertTrue(bs_empty.is_on)
        self.assertEqual(bs_empty.extra_state_attributes["percent_ready"], 100)
        self.assertEqual(bs_empty.extra_state_attributes["active_day"], "2026-12-02")

        # 2 active-day items + 1 unrelated day item -> False -> 50% -> True (100%)
        coord = FakeCoord(
            [
                {"id": "a1", "child": "Emil", "date": "2026-12-02", "title": "Idrætstøj"},
                {"id": "a2", "child": "Alma", "date": "2026-12-02", "title": "Regntøj"},
                {"id": "a3", "child": "Emil", "date": "2026-12-01", "title": "Gammel"},
            ]
        )
        bs = self.bs_mod.AulaSchoolBagReadyBinarySensor(coord, entry)
        self.assertFalse(bs.is_on)
        self.assertEqual(
            bs.extra_state_attributes,
            {
                "active_day": "2026-12-02",
                "active_day_label": "I morgen",
                "is_weekend_rollover": False,
                "total_active": 2,
                "completed_active": 0,
                "remaining_active": 2,
                "percent_ready": 0,
                "summary": "Emil: Idrætstøj · Alma: Regntøj",
                "source_unavailable": False,
            },
        )

        coord.completed_ids["a1"] = "2026-12-01"
        self.assertFalse(bs.is_on)
        self.assertEqual(bs.extra_state_attributes["completed_active"], 1)
        self.assertEqual(bs.extra_state_attributes["remaining_active"], 1)
        self.assertEqual(bs.extra_state_attributes["percent_ready"], 50)

        coord.completed_ids["a2"] = "2026-12-01"
        self.assertTrue(bs.is_on)
        self.assertEqual(bs.extra_state_attributes["completed_active"], 2)
        self.assertEqual(bs.extra_state_attributes["remaining_active"], 0)
        self.assertEqual(bs.extra_state_attributes["percent_ready"], 100)

    def test_refresh_button_triggers_force_refresh(self) -> None:
        entry = sys.modules["homeassistant.config_entries"].ConfigEntry("e1")

        class FakeCoord:
            def __init__(self):
                self.force_calls = 0

            async def async_force_refresh(self):
                self.force_calls += 1

        coord = FakeCoord()
        added = []

        class FakeHass:
            data = {"aula_smart": {"e1": coord}}

        asyncio.run(self.btn_mod.async_setup_entry(FakeHass(), entry, added.extend))
        self.assertEqual(len(added), 1)
        btn = added[0]
        self.assertEqual(btn._attr_name, "Opdater nu")
        self.assertEqual(btn._attr_icon, "mdi:refresh")
        asyncio.run(btn.async_press())
        self.assertEqual(coord.force_calls, 1)

    def test_weekend_rollover_active_day_labels_and_lessons(self) -> None:
        sh_mod = _load_submodule("sensor_helpers")
        get_active = sh_mod.get_active_date_iso
        fmt_label = sh_mod.format_active_day_label
        is_rollover = sh_mod.is_weekend_rollover

        # Regular Thursday evening -> Friday ("I morgen"), no weekend rollover
        self.assertEqual(get_active("2026-12-10", True), "2026-12-11")
        self.assertEqual(fmt_label("2026-12-10", "2026-12-11"), "I morgen")
        self.assertFalse(is_rollover("2026-12-10", True))

        # Friday daytime -> Friday ("I dag"), no rollover
        self.assertEqual(get_active("2026-12-11", False), "2026-12-11")
        self.assertEqual(fmt_label("2026-12-11", "2026-12-11"), "I dag")
        self.assertFalse(is_rollover("2026-12-11", False))

        # Friday evening -> Monday 14/12 ("Mandag 14/12"), rollover=True
        self.assertEqual(get_active("2026-12-11", True), "2026-12-14")
        self.assertEqual(fmt_label("2026-12-11", "2026-12-14"), "Mandag 14/12")
        self.assertTrue(is_rollover("2026-12-11", True))

        # Saturday & Sunday (both show_tomorrow False/True) -> Monday 14/12
        for weekend_iso in ("2026-12-12", "2026-12-13"):
            for show_tmr in (False, True):
                active = get_active(weekend_iso, show_tmr)
                self.assertEqual(active, "2026-12-14")
                self.assertEqual(fmt_label(weekend_iso, active), "Mandag 14/12")
                self.assertTrue(is_rollover(weekend_iso, show_tmr))

        # End-to-end check on sensors & binary_sensor on Friday evening (2026-12-11)
        entry = sys.modules["homeassistant.config_entries"].ConfigEntry("e1")
        monday_lessons = [{"subject": "Matematik", "start": "08:15", "end": "09:45", "note": "Lokale 4"}]
        friday_lessons = [{"subject": "Dansk", "start": "08:15", "end": "09:45", "note": None}]

        class WeekendCoord:
            completed_ids = {}
            data = {
                "today": "2026-12-11",
                "updated": "2026-12-11T17:15:00Z",
                "children": [{"name": "Emil", "showTomorrow": True, "flipReason": "checked_out"}],
                "children_status": [
                    {
                        "name": "Emil",
                        "institution_type": "school",
                        "presence_state": "Hentet",
                        "picked_up_by": "Anders Jensen (Far)",
                        "show_tomorrow": True,
                        "flip_reason": "checked_out",
                    }
                ],
                "today_lessons": {"Emil": friday_lessons},
                "tomorrow_lessons": {"Emil": []},
                "next_school_day_lessons": {"Emil": monday_lessons},
                "lessons_by_date": {
                    "2026-12-11": {"Emil": friday_lessons},
                    "2026-12-12": {"Emil": []},
                    "2026-12-14": {"Emil": monday_lessons},
                },
                "husk": [
                    {"id": "m1", "child": "Emil", "date": "2026-12-14", "title": "Husk idrætstøj"},
                ],
            }

        coord = WeekendCoord()
        fam = self.sensor_mod.AulaFamilyHuskSensor(coord, entry).extra_state_attributes
        self.assertEqual(fam["active_day"], "2026-12-14")
        self.assertEqual(fam["active_day_label"], "Mandag 14/12")
        self.assertTrue(fam["is_weekend_rollover"])
        self.assertEqual(len(fam["active_day_items"]), 1)
        self.assertEqual(fam["active_lessons"]["Emil"], monday_lessons)
        self.assertEqual(fam["children_status"][0]["picked_up_short"], "Far")

        child = self.sensor_mod.AulaChildHuskSensor(coord, entry, "Emil").extra_state_attributes
        self.assertEqual(child["active_date"], "2026-12-14")
        self.assertEqual(child["active_day"], "2026-12-14")
        self.assertEqual(child["active_day_label"], "Mandag 14/12")
        self.assertTrue(child["is_weekend_rollover"])
        self.assertEqual(child["active_lessons"], monday_lessons)
        self.assertEqual(len(child["active_items"]), 1)

        bs = self.bs_mod.AulaSchoolBagReadyBinarySensor(coord, entry)
        self.assertFalse(bs.is_on)
        self.assertEqual(bs.extra_state_attributes["active_day"], "2026-12-14")
        self.assertEqual(bs.extra_state_attributes["active_day_label"], "Mandag 14/12")
        self.assertTrue(bs.extra_state_attributes["is_weekend_rollover"])
        self.assertEqual(bs.extra_state_attributes["total_active"], 1)

        # Collector collects Monday lessons on Friday evening into next_school_day_lessons
        dt_mod = sys.modules["homeassistant.util.dt"]
        orig_now = dt_mod.now
        dt_mod.now = lambda: datetime(2026, 12, 11, 17, 30, tzinfo=timezone.utc)
        try:
            @dataclass
            class FakeState:
                entity_id: str
                state: str
                attributes: dict

            class FakeStates:
                def __init__(self, items):
                    self._items = items

                def get(self, eid):
                    return next((s for s in self._items if s.entity_id == eid), None)

            class FakeServices:
                def has_service(self, _d, _s):
                    return False

                async def async_call(self, domain, service, data, **_kw):
                    if domain == "calendar" and service == "get_events":
                        return {
                            data["entity_id"]: {
                                "events": [
                                    {
                                        "summary": "Svømning",
                                        "start": "2026-12-14T09:00:00+01:00",
                                        "end": "2026-12-14T10:30:00+01:00",
                                        "location": "Svømmehal",
                                    }
                                ]
                            }
                        }
                    return {}

            class FakeHass:
                states = FakeStates(
                    [
                        FakeState("sensor.skole_emil", "Hentet", {"exitWith": "Anders Jensen (Far)"}),
                        FakeState("calendar.skoleskema_emil", "off", {}),
                    ]
                )
                services = FakeServices()
                data = {}

            _payload, snap = asyncio.run(
                self.collector.async_collect_reconcile_and_snapshot(
                    FakeHass(),
                    children_cfg=[
                        {
                            "name": "Emil",
                            "sensor_entity_id": "sensor.skole_emil",
                            "calendar_entity_id": "calendar.skoleskema_emil",
                            "institution_type": "school",
                        }
                    ],
                    enabled_gear_rules=["svoemning"],
                    evening_flip_hour=16,
                    enable_posts_messages=False,
                    use_onnx_gate=False,
                    notes=[],
                )
            )
            self.assertEqual(snap["tomorrow_lessons"]["Emil"], [])
            self.assertEqual(snap["next_school_day_lessons"]["Emil"][0]["subject"], "Svømning")
            self.assertEqual(snap["lessons_by_date"]["2026-12-14"]["Emil"][0]["subject"], "Svømning")
            self.assertNotIn("picked_up_by", snap["children_status"][0])
            self.assertEqual(snap["children_status"][0]["picked_up_short"], "Far")
        finally:
            dt_mod.now = orig_now

    def test_picked_up_short_formatting(self) -> None:
        fmt = self.collector.format_picked_up_short
        self.assertEqual(fmt("Anders Jensen (Far)"), "Far")
        self.assertEqual(fmt("Mette Holm Madsen (Mor)"), "Mor")
        self.assertEqual(fmt("Kirsten Møller (Bedstemor)"), "Bedstemor")
        self.assertEqual(fmt("Bodil Lund (Farmor)"), "Farmor")
        self.assertEqual(fmt("Sofie Hansen"), "Sofie")
        self.assertEqual(fmt("Far"), "Far")
        self.assertEqual(fmt("Sofie Hansen (Kontaktperson i klubben)"), "Sofie")
        self.assertEqual(fmt("Mormor (20304050)"), "Mormor")
        self.assertEqual(fmt("Anders (+45 20 30 40 50)"), "Anders")
        self.assertIsNone(fmt("+4520304050"))
        self.assertIsNone(fmt("20304050"))
        long_word = fmt("ChristofferAlexanderHansen")
        self.assertIsNotNone(long_word)
        self.assertLessEqual(len(long_word), 16)
        self.assertTrue(long_word.endswith("…"))
        self.assertIsNone(fmt(None))
        self.assertIsNone(fmt(""))
        self.assertIsNone(fmt("n/a"))

    def test_timetable_subject_cleaning_and_abbreviations(self) -> None:
        clean = self.collector._clean_lesson_subject
        cases = {
            "DAN, Anders Holm": "Dansk",
            "MAT, Mette Bak": "Matematik",
            "IDR, VIKAR: Søren Lind": "Idræt",
            "ENG, Kirsten Krogh": "Engelsk",
            "BIL, Lasse Nørgaard": "Billedkunst",
            "MUS, Trine Dal": "Musik",
            "N/T, Henrik Holm": "Natur/Tek",
            "NT, Henrik Holm": "Natur/Tek",
            "KRI, Louise Møller": "Kristendom",
            "HDS, Sofie Kjær": "Håndværk",
            "H&D, Sofie Kjær": "Håndværk",
            "SVØ, Jakob Friis": "Svømning",
            "BIB, Karen Vester": "Bibliotek",
            "USU, Thomas Bruun": "Understøttende",
            "BHK, Rikke Dam": "Børnehaveklasse",
            "Mini SFO, Anders Holm": "SFO",
            "Udeskole, Anders Holm": "Udeskole",
            "Idræt": "Idræt",
        }
        for raw, expected in cases.items():
            self.assertEqual(clean(raw), expected, raw)

    def test_timetable_utc_conversion_overlay_suppression_and_merging(self) -> None:
        dt_mod = sys.modules["homeassistant.util.dt"]
        orig_now = dt_mod.now
        dt_mod.now = lambda: datetime(2026, 12, 11, 17, 30, tzinfo=ZoneInfo("Europe/Copenhagen"))
        try:
            @dataclass
            class FakeState:
                entity_id: str
                state: str
                attributes: dict

            class FakeStates:
                def __init__(self, items):
                    self._items = items

                def get(self, eid):
                    return next((s for s in self._items if s.entity_id == eid), None)

            monday_events = [
                # Double IDR lesson in UTC (+00:00 -> CET +01:00 = 08:00-09:30) + PÆD overlays + dup
                {
                    "summary": "IDR, VIKAR: Søren Lind",
                    "start": "2026-12-14T07:00:00+00:00",
                    "end": "2026-12-14T07:45:00+00:00",
                    "location": "Hal 1",
                },
                {
                    "summary": "PÆD, Lasse Nørgaard",
                    "start": "2026-12-14T07:00:00+00:00",
                    "end": "2026-12-14T07:45:00+00:00",
                },
                {
                    "summary": "IDR, Mette Bak",
                    "start": "2026-12-14T07:00:00+00:00",
                    "end": "2026-12-14T07:45:00+00:00",
                },
                {
                    "summary": "IDR, VIKAR: Søren Lind",
                    "start": "2026-12-14T07:45:00Z",
                    "end": "2026-12-14T08:30:00Z",
                },
                {
                    "summary": "PÆD, Lasse Nørgaard",
                    "start": "2026-12-14T07:45:00Z",
                    "end": "2026-12-14T08:30:00Z",
                },
                # 4x consecutive DAN blocks (10:00-13:00 CET) + Støt/TIMA overlays
                {
                    "summary": "DAN, Anders Holm",
                    "start": "2026-12-14T09:00:00+00:00",
                    "end": "2026-12-14T09:45:00+00:00",
                    "location": "Lokale 4",
                },
                {
                    "summary": "Støt, Henrik Holm",
                    "start": "2026-12-14T09:00:00+00:00",
                    "end": "2026-12-14T09:45:00+00:00",
                },
                {
                    "summary": "TIMA, Trine Dal",
                    "start": "2026-12-14T09:00:00+00:00",
                    "end": "2026-12-14T09:45:00+00:00",
                },
                {
                    "summary": "DAN, Anders Holm",
                    "start": "2026-12-14T09:45:00+00:00",
                    "end": "2026-12-14T10:30:00+00:00",
                },
                {
                    "summary": "DAN, Anders Holm",
                    "start": "2026-12-14T10:30:00+00:00",
                    "end": "2026-12-14T11:15:00+00:00",
                },
                {
                    "summary": "DAN, Anders Holm",
                    "start": "2026-12-14T11:15:00+00:00",
                    "end": "2026-12-14T12:00:00+00:00",
                },
                # Mini SFO + standalone Støtte at unoccupied slot + all-day Bibliotek
                {
                    "summary": "Mini SFO, Anders Holm",
                    "start": "2026-12-14T12:00:00+00:00",
                    "end": "2026-12-14T13:00:00+00:00",
                },
                {
                    "summary": "Støtte, Karen Vester",
                    "start": "2026-12-14T13:15:00+00:00",
                    "end": "2026-12-14T14:00:00+00:00",
                },
                {
                    "summary": "BIB, Karen Vester",
                    "start": "2026-12-14",
                    "end": "2026-12-15",
                },
            ]

            class FakeServices:
                def has_service(self, _d, _s):
                    return False

                async def async_call(self, domain, service, data, **_kw):
                    if domain == "calendar" and service == "get_events":
                        return {data["entity_id"]: {"events": monday_events}}
                    return {}

            class FakeHass:
                states = FakeStates(
                    [
                        FakeState("sensor.skole_emil", "Hentet", {}),
                        FakeState("calendar.skoleskema_emil", "off", {}),
                    ]
                )
                services = FakeServices()
                data = {}

            payload, snap = asyncio.run(
                self.collector.async_collect_reconcile_and_snapshot(
                    FakeHass(),
                    children_cfg=[
                        {
                            "name": "Emil",
                            "sensor_entity_id": "sensor.skole_emil",
                            "calendar_entity_id": "calendar.skoleskema_emil",
                            "institution_type": "school",
                        }
                    ],
                    enabled_gear_rules=["idraet", "bibliotek"],
                    evening_flip_hour=16,
                    enable_posts_messages=False,
                    use_onnx_gate=False,
                    notes=[],
                )
            )
            mon = snap["next_school_day_lessons"]["Emil"]
            self.assertEqual(
                [(x["start"], x["end"], x["subject"]) for x in mon],
                [
                    ("08:00", "09:30", "Idræt"),
                    ("10:00", "13:00", "Dansk"),
                    ("13:00", "14:00", "SFO"),
                    ("14:15", "15:00", "Støtte"),
                    (None, None, "Bibliotek"),
                ],
            )
            self.assertEqual(mon[0]["note"], "Hal 1")
            self.assertEqual(mon[1]["note"], "Lokale 4")
            # Engine payload preserves exact gear subjects (Idræt, Bibliotek) cleanly
            engine_subjects = [x["subject"] for x in payload["children"][0]["timetableLessons"]]
            self.assertIn("Idræt", engine_subjects)
            self.assertIn("Bibliotek", engine_subjects)
            self.assertNotIn("PÆD", engine_subjects)
            self.assertNotIn("Støt", engine_subjects)
            self.assertNotIn("TIMA", engine_subjects)
        finally:
            dt_mod.now = orig_now

    def test_collect_children_status_upgrades_stale_school_to_kindergarten(self) -> None:
        @dataclass
        class FakeState:
            entity_id: str
            state: str
            attributes: dict

        class FakeStates:
            def __init__(self, items):
                self._items = items

            def get(self, eid):
                return next((s for s in self._items if s.entity_id == eid), None)

        class FakeHass:
            states = FakeStates(
                [
                    FakeState(
                        "sensor.skovbo_alma",
                        "Kommet/Til stede",
                        {"ugeplan": "Not available", "checkInTime": "07:55"},
                    ),
                    FakeState("calendar.skoleskema_alma", "off", {}),
                    FakeState(
                        "sensor.nord_skole_emil",
                        "7",
                        {"ugeplan": "Not available", "checkInTime": "08:00"},
                    ),
                    FakeState("calendar.skoleskema_emil", "off", {}),
                    FakeState(
                        "sensor.nord_skole_noah",
                        "Kommet/Til stede",
                        {
                            "ugeplan": "<h3>Mandag 14/12</h3><p>Dansk og matematik. Husk madpakke og drikkedunk.</p>",
                            "checkInTime": "08:00",
                        },
                    ),
                    FakeState("calendar.skoleskema_noah", "off", {}),
                ]
            )

            class _Services:
                def has_service(self, _d, _s):
                    return False

                async def async_call(self, domain, service, data, **_kw):
                    if domain == "calendar" and service == "get_events":
                        eid = data["entity_id"]
                        if eid == "calendar.skoleskema_emil":
                            return {
                                eid: {
                                    "events": [
                                        {
                                            "summary": "DAN, Anders Holm",
                                            "start": "2026-12-02T07:00:00+00:00",
                                            "end": "2026-12-02T07:45:00+00:00",
                                        }
                                    ]
                                }
                            }
                        return {eid: {"events": []}}
                    return {}

            services = _Services()
            data = {}

        # Direct status check when no calendar is configured
        direct = self.collector.collect_children_status(
            FakeHass(),
            [
                {
                    "name": "Alma",
                    "sensor_entity_id": "sensor.skovbo_alma",
                    "calendar_entity_id": "",
                    "institution_type": "school",
                }
            ],
        )
        self.assertEqual(direct[0]["institution_type"], "kindergarten")

        # Full reconcile+snapshot when Aula creates an empty calendar for kindergarten
        payload, snap = asyncio.run(
            self.collector.async_collect_reconcile_and_snapshot(
                FakeHass(),
                children_cfg=[
                    {
                        "name": "Alma",
                        "sensor_entity_id": "sensor.skovbo_alma",
                        "calendar_entity_id": "calendar.skoleskema_alma",
                        "institution_type": "school",  # stale + empty cal + "Not available" -> kindergarten
                    },
                    {
                        "name": "Emil",
                        "sensor_entity_id": "sensor.nord_skole_emil",
                        "calendar_entity_id": "calendar.skoleskema_emil",
                        "institution_type": "school",  # has lessons -> stays school
                    },
                    {
                        "name": "Noah",
                        "sensor_entity_id": "sensor.nord_skole_noah",
                        "calendar_entity_id": "calendar.skoleskema_noah",
                        "institution_type": "school",  # empty cal, substantive ugeplan -> stays school
                    },
                ],
                enabled_gear_rules=["idraet"],
                evening_flip_hour=16,
                enable_posts_messages=False,
                use_onnx_gate=False,
                notes=[],
            )
        )
        snap_types = {s["name"]: s["institution_type"] for s in snap["children_status"]}
        payload_types = {c["name"]: c["institutionType"] for c in payload["children"]}
        self.assertEqual(snap_types, {"Alma": "kindergarten", "Emil": "school", "Noah": "school"})
        self.assertEqual(payload_types, {"Alma": "kindergarten", "Emil": "school", "Noah": "school"})


class TestV050RichDataAndWebSocket(unittest.TestCase):
    def setUp(self) -> None:
        _install_ha_stubs()
        self.const = _load_submodule("const")
        self.collector = _load_submodule("aula_collector")
        self.rich_data = _load_submodule("rich_data")
        self.coordinator_mod = _load_submodule("coordinator")
        self.upload_mod = _load_submodule("upload_view")
        self.ws_mod = _load_submodule("websocket_api")
        self.sensor_mod = _load_submodule("sensor")
        self.todo_mod = _load_submodule("todo")
        self.cal_mod = _load_submodule("calendar")
        self.bs_mod = _load_submodule("binary_sensor")
        self.engine_mod = _load_submodule("engine_client")

    def _make_fake_conn(self):
        class _FakeConn:
            def __init__(self):
                self.results = {}
                self.errors = {}

            def send_result(self, msg_id, payload=None):
                self.results[msg_id] = payload

            def send_error(self, msg_id, code, message):
                self.errors[msg_id] = (code, message)

        return _FakeConn()

    def test_birthdays_and_meetings_autodiscovery_and_dedup(self) -> None:
        class FakeState:
            def __init__(self, entity_id: str, state: str, attributes: dict):
                self.entity_id = entity_id
                self.state = state
                self.attributes = attributes

        class FakeStates:
            def __init__(self, items):
                self._items = items

            def async_all(self, domain=None):
                return [s for s in self._items if not domain or s.entity_id.startswith(f"{domain}.")]

            def get(self, eid):
                return next((s for s in self._items if s.entity_id == eid), None)

        class FakeServices:
            async def async_call(self, domain, service, data, **_kw):
                eid = data["entity_id"]
                if eid == "calendar.fodselsdage_emil":
                    return {
                        eid: {
                            "events": [
                                {"summary": "Emil: 🎂 Freja (8)", "start": "2026-12-02"},
                                {"summary": "Emil: 🎂 Freja (8)", "start": "2026-12-02"},  # duplicate
                                {"summary": "Emil: 🎂 Gammel (8)", "start": "2026-11-30"},  # past
                                {"summary": "Emil: 🎂 Sen (8)", "start": "2027-01-20"},  # > 35d
                            ]
                        }
                    }
                if eid == "calendar.samtaler_emil":
                    return {
                        eid: {
                            "events": [
                                {
                                    "summary": "Emil: Skole-hjem samtale",
                                    "start": "2026-12-10T14:30:00+00:00",
                                    "end": "2026-12-10T15:00:00+00:00",
                                    "location": "Lokale 12",
                                },
                                {
                                    "summary": "Emil: For sent møde",
                                    "start": "2027-03-10T14:30:00+00:00",
                                    "end": "2027-03-10T15:00:00+00:00",
                                },
                            ]
                        }
                    }
                return {eid: {"events": []}}

        class FakeHass:
            states = FakeStates([
                FakeState("calendar.fodselsdage_emil", "off", {"friendly_name": "Fødselsdage Emil"}),
                FakeState("calendar.samtaler_emil", "off", {"friendly_name": "Samtaler Emil"}),
                FakeState("calendar.skoleskema_emil", "off", {}),
            ])
            services = FakeServices()

        now_local = datetime(2026, 12, 1, 18, 0, tzinfo=ZoneInfo("Europe/Copenhagen"))
        children_cfg = [{"name": "Emil", "sensor_entity_id": "sensor.nord_skole_emil"}]
        bdays = asyncio.run(self.rich_data.async_fetch_birthdays(FakeHass(), children_cfg, now_local))
        self.assertEqual(
            bdays,
            [{"date": "2026-12-02", "name": "Freja (8)", "child": "Emil", "days_until": 1}],
        )
        meetings = asyncio.run(self.rich_data.async_fetch_meetings(FakeHass(), children_cfg, now_local))
        self.assertEqual(
            meetings,
            [
                {
                    "date": "2026-12-10",
                    "start": "15:30",
                    "end": "16:00",
                    "summary": "Skole-hjem samtale",
                    "location": "Lokale 12",
                    "child": "Emil",
                    "days_until": 9,
                }
            ],
        )

    def test_sleep_intervals_today_only_validation_rejects_yesterday(self) -> None:
        class FakeState:
            def __init__(self, entity_id: str, state: str, attributes: dict):
                self.entity_id = entity_id
                self.state = state
                self.attributes = attributes

        class FakeStates:
            def __init__(self, items):
                self._map = {s.entity_id: s for s in items}

            def get(self, eid):
                return self._map.get(eid)

            def async_all(self, _d=None):
                return list(self._map.values())

        class FakeHass:
            states = FakeStates([
                FakeState(
                    "sensor.skovbo_alma",
                    "Kommet/Til stede",
                    {
                        "sleepIntervals": [
                            # Yesterday's stale nap MUST be rejected!
                            {
                                "startTime": "2026-11-30T12:00:00+01:00",
                                "endTime": "2026-11-30T13:30:00+01:00",
                            },
                            # Bare time with NO date MUST be rejected!
                            {"startTime": "09:30", "endTime": "10:15"},
                            # Valid today nap (UTC -> CET 12:15-13:45 = 90 min)
                            {
                                "startTime": "2026-12-01T11:15:00+00:00",
                                "endTime": "2026-12-01T12:45:00+00:00",
                            },
                        ]
                    },
                ),
                FakeState("sensor.nord_skole_emil", "Kommet/Til stede", {"sleepIntervals": []}),
            ])

        children_cfg = [
            {"name": "Alma", "sensor_entity_id": "sensor.skovbo_alma", "institution_type": "nursery"},
            {"name": "Emil", "sensor_entity_id": "sensor.nord_skole_emil", "institution_type": "school"},
        ]
        sleep_map = self.rich_data.extract_sleep_by_child(FakeHass(), children_cfg, "2026-12-01")
        self.assertEqual(sleep_map, {"Alma": [{"start": "12:15", "end": "13:45", "duration_min": 90}]})
        self.assertEqual(self.rich_data.format_sleep_summary(sleep_map["Alma"]), "12:15–13:45 (1t 30m)")
        self.assertIsNone(self.rich_data.format_sleep_summary(sleep_map.get("Emil")))

    def test_week_plans_sanitization_and_mon_fri_week_schedules(self) -> None:
        class FakeState:
            def __init__(self, entity_id: str, state: str, attributes: dict):
                self.entity_id = entity_id
                self.state = state
                self.attributes = attributes

        class FakeStates:
            def __init__(self, items):
                self._map = {s.entity_id: s for s in items}

            def get(self, eid):
                return self._map.get(eid)

            def async_all(self, _d=None):
                return list(self._map.values())

        class FakeServices:
            async def async_call(self, _d, _s, data, **_kw):
                eid = data["entity_id"]
                if eid == "calendar.skoleskema_emil":
                    return {
                        eid: {
                            "events": [
                                {"summary": "IDR, Anders Holm", "start": "2026-11-30T07:00:00+00:00", "end": "2026-11-30T07:45:00+00:00"},
                                {"summary": "PÆD, Støtte Person", "start": "2026-11-30T07:00:00+00:00", "end": "2026-11-30T07:45:00+00:00"},
                                {"summary": "IDR, Anders Holm", "start": "2026-11-30T07:45:00+00:00", "end": "2026-11-30T08:30:00+00:00"},
                                {"summary": "MAT, Sofie Holm", "start": "2026-12-02T09:00:00+00:00", "end": "2026-12-02T09:45:00+00:00"},
                            ]
                        }
                    }
                return {eid: {"events": []}}

        class FakeHass:
            states = FakeStates([
                FakeState(
                    "sensor.nord_skole_emil",
                    "Kommet/Til stede",
                    {
                        "ugeplan": '<script>alert(1)</script><style>.x{}</style><h3 onclick="bad()">Mandag</h3><p>Husk <a href="javascript:alert(1)">madpakke</a></p><ul><li>Drikkedunk</li></ul>',
                        "ugeplan_next": "<p>Næste uge: Julehygge</p>",
                    },
                ),
                FakeState("sensor.skovbo_alma", "Kommet/Til stede", {"ugeplan": "Not available"}),
                FakeState("calendar.skoleskema_emil", "off", {}),
            ])
            services = FakeServices()

        children_cfg = [
            {"name": "Emil", "sensor_entity_id": "sensor.nord_skole_emil", "calendar_entity_id": "calendar.skoleskema_emil", "institution_type": "school"},
            {"name": "Alma", "sensor_entity_id": "sensor.skovbo_alma", "calendar_entity_id": "", "institution_type": "kindergarten"},
        ]
        plans = self.rich_data.build_week_plans(FakeHass(), children_cfg, date(2026, 12, 1))
        self.assertIn("Emil", plans)
        self.assertNotIn("Alma", plans)
        cur = plans["Emil"]["current_html_clean"]
        self.assertNotIn("<script", cur)
        self.assertNotIn("alert(1)", cur)
        self.assertNotIn("onclick", cur)
        self.assertNotIn("javascript:", cur)
        self.assertIn("Mandag", cur)
        self.assertIn("Husk madpakke", cur)
        self.assertIn("• Drikkedunk", cur)
        self.assertEqual(plans["Emil"]["current_week_label"], "Uge 49")
        self.assertEqual(plans["Emil"]["next_week_label"], "Uge 50")

        now_local = datetime(2026, 12, 1, 18, 0, tzinfo=ZoneInfo("Europe/Copenhagen"))
        sched = asyncio.run(self.rich_data.async_build_week_schedules(FakeHass(), children_cfg, now_local, "2026-12-02"))
        self.assertEqual(len(sched["Emil"]), 5)
        self.assertEqual([d["short_day"] for d in sched["Emil"]], ["Man", "Tir", "Ons", "Tor", "Fre"])
        self.assertEqual(sched["Emil"][0]["lessons"], [{"subject": "Idræt", "start": "08:00", "end": "09:30", "note": None}])
        self.assertEqual(sched["Emil"][2]["lessons"], [{"subject": "Matematik", "start": "10:00", "end": "10:45", "note": None}])

    def test_dismiss_action_hides_across_all_platforms_and_restore_brings_back(self) -> None:
        from homeassistant.config_entries import ConfigEntry

        class FakeStates:
            def get(self, _eid):
                return None

            def async_all(self, _d=None):
                return []

        class FakeHass:
            states = FakeStates()
            data = {}

        entry = ConfigEntry(
            entry_id="e_dismiss",
            data={"children": [{"name": "Emil", "sensor_entity_id": "sensor.nord_skole_emil"}]},
        )
        hass = FakeHass()
        coord = self.coordinator_mod.AulaSmartCoordinator(hass, entry, object())
        coord.data = {
            "today": "2026-12-01",
            "children": [{"name": "Emil", "showTomorrow": True, "flipReason": "evening"}],
            "actions": [
                {"id": "a1", "child": "Emil", "date": "2026-12-02", "type": "husk", "stream": "kid_packing", "title": "Husk idrætstøj"},
                {"id": "p1", "child": "Emil", "deadline": "2026-12-03", "type": "betaling", "stream": "parent_task", "title": "Betal 50 kr."},
            ],
            "husk": [
                {"id": "a1", "child": "Emil", "date": "2026-12-02", "type": "husk", "stream": "kid_packing", "title": "Husk idrætstøj"},
            ],
            "parentTasks": [
                {"id": "p1", "child": "Emil", "deadline": "2026-12-03", "type": "betaling", "stream": "parent_task", "title": "Betal 50 kr."},
            ],
            "postSummaries": [],
        }
        hass.data = {self.const.DOMAIN: {entry.entry_id: coord}}

        fam = self.sensor_mod.AulaFamilyHuskSensor(coord, entry)
        child_s = self.sensor_mod.AulaChildHuskSensor(coord, entry, "Emil")
        parent_s = self.sensor_mod.AulaParentTasksSensor(coord, entry)
        child_todo = self.todo_mod.AulaChildPackingTodo(coord, entry, "Emil")
        parent_todo = self.todo_mod.AulaParentTasksTodo(coord, entry)
        cal = self.cal_mod.AulaSmartCalendar(coord, entry)
        bs = self.bs_mod.AulaSchoolBagReadyBinarySensor(coord, entry)

        self.assertEqual(fam.native_value, 1)
        self.assertEqual(child_s.native_value, 1)
        self.assertEqual(parent_s.native_value, 1)
        self.assertEqual(len(child_todo.todo_items), 1)
        self.assertEqual(len(parent_todo.todo_items), 1)
        self.assertEqual(len(cal._build_events()), 2)
        self.assertFalse(bs.is_on)

        conn = self._make_fake_conn()
        asyncio.run(self.ws_mod.ws_dismiss_action(hass, conn, {"id": 1, "type": "aula_smart/dismiss_action", "action_id": "a1", "dismissed": True}))
        self.assertEqual(conn.results[1], {"ok": True, "dismissed_count": 1})
        self.assertEqual(fam.native_value, 0)
        self.assertEqual(child_s.native_value, 0)
        self.assertEqual(len(child_todo.todo_items), 0)
        self.assertEqual(len(cal._build_events()), 1)
        self.assertTrue(bs.is_on)  # dismissed item no longer blocks bag readiness

        asyncio.run(self.ws_mod.ws_dismiss_action(hass, conn, {"id": 2, "type": "aula_smart/dismiss_action", "action_id": "p1", "dismissed": True}))
        self.assertEqual(parent_s.native_value, 0)
        self.assertEqual(len(parent_todo.todo_items), 0)
        self.assertEqual(len(cal._build_events()), 0)

        # Rich data returns dismissed_items for 1-click Restore
        asyncio.run(self.ws_mod.ws_get_rich_data(hass, conn, {"id": 3, "type": "aula_smart/get_rich_data"}))
        self.assertEqual({i["id"] for i in conn.results[3]["dismissed_items"]}, {"a1", "p1"})

        # Restore a1 -> reappears everywhere immediately
        asyncio.run(self.ws_mod.ws_dismiss_action(hass, conn, {"id": 4, "type": "aula_smart/dismiss_action", "action_id": "a1", "dismissed": False}))
        self.assertEqual(conn.results[4], {"ok": True, "dismissed_count": 1})
        self.assertEqual(fam.native_value, 1)
        self.assertEqual(child_s.native_value, 1)
        self.assertEqual(len(child_todo.todo_items), 1)
        self.assertEqual(len(cal._build_events()), 1)
        self.assertFalse(bs.is_on)

    def test_parse_upload_size_guard_engine_delegation_and_save_draft(self) -> None:
        import base64
        from homeassistant.config_entries import ConfigEntry

        class FakeState:
            def __init__(self, entity_id: str, state: str, attributes: dict):
                self.entity_id = entity_id
                self.state = state
                self.attributes = attributes

        class FakeStates:
            def get(self, eid):
                if eid == "sensor.skovbo_alma":
                    return FakeState(eid, "Kommet/Til stede", {
                        "sleepIntervals": [{"startTime": "2026-12-01T12:15:00+01:00", "endTime": "2026-12-01T13:45:00+01:00"}]
                    })
                return None

            def async_all(self, _d=None):
                return []

        class FakeServices:
            def has_service(self, _d, _s):
                return False

        class FakeHass:
            states = FakeStates()
            services = FakeServices()
            data = {}
            _ws_commands = []

            async def async_add_executor_job(self, fn, *args):
                return fn(*args)

        class FakeClient:
            def __init__(self):
                self.parse_calls = []

            async def async_health(self):
                return self.engine_health

            async def async_reconcile(self, _payload):
                return {
                    "ok": True, "today": "2026-12-01", "parserVersion": "1.0.0",
                    "children": [{"name": "Alma", "showTomorrow": False, "flipReason": "today"}],
                    "actions": [], "husk": [], "parentTasks": [], "postSummaries": [],
                }

            async def async_parse_document(self, **kwargs):
                self.parse_calls.append(kwargs)
                return {
                    "ok": True,
                    "extraction": {"method": "ocr", "ocrUsed": True, "pagesProcessed": 1, "textLength": 42},
                    "actions": [
                        {
                            "id": "ocr_1", "child": kwargs.get("child") or "Alma", "date": "2026-12-04",
                            "type": "tur", "stream": "kid_packing", "completionKind": "pakket",
                            "title": "Husk nissehue til juletur", "quote": "Fredag 4/12: husk nissehue",
                        }
                    ],
                }

        client = FakeClient()
        client.engine_health = self.engine_mod.EngineHealth(
            ok=True, engine="aula-local-engine", version="0.1.0", parser_version="1.0.0",
            ocr_enabled=True, ocr_available=True, onnx_enabled=False, onnx_available=False,
            onnx_ready=False, onnx_model_id=None,
        )
        entry = ConfigEntry(
            entry_id="e_draft",
            data={"children": [{"name": "Alma", "sensor_entity_id": "sensor.skovbo_alma", "institution_type": "nursery"}]},
        )
        hass = FakeHass()
        coord = self.coordinator_mod.AulaSmartCoordinator(hass, entry, client)
        hass.data = {self.const.DOMAIN: {entry.entry_id: coord}}
        conn = self._make_fake_conn()

        # 1) Reject > 10 MB multipart upload cleanly (HTTP 413) without calling engine
        view = self.upload_mod.AulaSmartParseUploadView(hass)
        self.assertTrue(view.requires_auth)
        self.assertEqual(view.url, self.const.UPLOAD_API_PATH)
        status, body = asyncio.run(
            _post_multipart(
                view,
                fields={"filename": "huge.pdf", "mime_type": "application/pdf"},
                file_bytes=b"A" * (self.const.MAX_MEDIA_FILE_BYTES + 128),
                filename="huge.pdf",
                file_mime="application/pdf",
            )
        )
        self.assertEqual(status, 413)
        self.assertEqual(body["code"], "payload_too_large")
        self.assertEqual(len(client.parse_calls), 0)

        # 2) Valid multipart upload delegates to engine WITHOUT saving
        status2, body2 = asyncio.run(
            _post_multipart(
                view,
                fields={"child": "Alma", "title": "Juletur", "filename": "seddel.jpg", "mime_type": "image/jpeg"},
                file_bytes=b"fake-jpeg-bytes",
                filename="seddel.jpg",
                file_mime="image/jpeg",
            )
        )
        self.assertEqual(status2, 200)
        self.assertTrue(body2["ok"])
        self.assertEqual(len(body2["draft_actions"]), 1)
        self.assertEqual(body2["draft_actions"][0]["title"], "Husk nissehue til juletur")
        self.assertEqual(client.parse_calls[0]["content_base64"], base64.b64encode(b"fake-jpeg-bytes").decode("ascii"))
        self.assertEqual(len(coord.manual_actions), 0)  # NOT saved yet!

        # 3) save_draft persists items, triggers refresh, and exposes sleep_today + draft across entities
        asyncio.run(self.ws_mod.ws_save_draft(hass, conn, {
            "id": 12, "type": "aula_smart/save_draft", "title": "Juletur", "child": "Alma", "is_ocr": True,
            "items": [
                {"title": "Husk nissehue", "date": "2026-12-04", "type": "tur"},
                {"title": "Betal 40 kr. til juleklip", "deadline": "2026-12-03", "type": "betaling", "amount_dkk": 40},
            ],
        }))
        self.assertEqual(conn.results[12], {"ok": True, "saved_count": 2})
        self.assertEqual(len(coord.manual_actions), 2)
        self.assertEqual(len(coord._store._data["manual_actions"]), 2)
        self.assertEqual(coord.data["children_status"][0]["sleep_today"], "12:15–13:45 (1t 30m)")

        fam = self.sensor_mod.AulaFamilyHuskSensor(coord, entry)
        parent_s = self.sensor_mod.AulaParentTasksSensor(coord, entry)
        cal = self.cal_mod.AulaSmartCalendar(coord, entry)
        self.assertEqual(fam.native_value, 1)
        self.assertEqual(parent_s.native_value, 1)
        self.assertEqual(len(cal._build_events()), 2)

        # 4) WS command registration is idempotent and registers all 3 remaining commands; HTTP view is idempotent
        self.ws_mod.async_register_websocket_commands(hass)
        self.ws_mod.async_register_websocket_commands(hass)
        self.assertEqual(len(hass._ws_commands), 3)
        registered_views = []
        from types import SimpleNamespace
        hass.http = SimpleNamespace(register_view=lambda v: registered_views.append(v))
        self.upload_mod.async_register_upload_view(hass)
        self.upload_mod.async_register_upload_view(hass)
        self.assertEqual(len(registered_views), 1)
        self.assertIsInstance(registered_views[0], self.upload_mod.AulaSmartParseUploadView)

    def test_rich_data_shared_calendars_malformed_dates_and_active_day_parity(self) -> None:
        class FakeState:
            def __init__(self, entity_id: str, state: str, attributes: dict):
                self.entity_id = entity_id
                self.state = state
                self.attributes = attributes

        class FakeStates:
            def __init__(self, items):
                self._items = items

            def async_all(self, domain=None):
                return [s for s in self._items if not domain or s.entity_id.startswith(f"{domain}.")]

            def get(self, eid):
                return next((s for s in self._items if s.entity_id == eid), None)

        class FakeServices:
            async def async_call(self, domain, service, data, **_kw):
                eid = data["entity_id"]
                if eid == "calendar.aula_fodselsdage":
                    return {
                        eid: {
                            "events": [
                                {"summary": "Emil: 🎂 Noah (8)", "start": "2026-12-03"},
                                {"summary": "🎂 Fælles ven (8)", "start": "2026-12-04"},
                                {"summary": "🎂 Ugyldig dato", "start": "2026-02-30"},
                            ]
                        }
                    }
                if eid == "calendar.foedselsdage_emil":
                    return {eid: {"events": [{"summary": "🎂 Maja (8)", "start": "2026-12-05"}]}}
                if eid == "calendar.aula_fodselsdage_emma":
                    return {eid: {"events": [{"summary": "🎂 Oskar (9)", "start": "2026-12-06"}]}}
                if eid == "calendar.aula_samtaler":
                    return {
                        eid: {
                            "events": [
                                {"summary": "Emil: Skole-hjem samtale", "start": "2026-12-09T14:00:00+00:00"},
                                {"summary": "Fælles samtale", "start": "2026-12-10T15:00:00+00:00"},
                                {"summary": "Ugyldig samtale", "start": "2026-13-45"},
                            ]
                        }
                    }
                return {eid: {"events": []}}

        class FakeHass:
            states = FakeStates([
                FakeState("calendar.aula_fodselsdage", "off", {"friendly_name": "Aula Fødselsdage"}),
                FakeState("calendar.foedselsdage_emil", "off", {"friendly_name": "Fødselsdage Emil"}),
                FakeState("calendar.aula_fodselsdage_emma", "off", {"friendly_name": "Aula Fødselsdage Emma"}),
                FakeState("calendar.aula_samtaler", "off", {"friendly_name": "Aula Samtaler"}),
            ])
            services = FakeServices()

        now_local = datetime(2026, 12, 1, 18, 0, tzinfo=ZoneInfo("Europe/Copenhagen"))
        children_cfg = [{"name": "Emil", "sensor_entity_id": "sensor.nord_skole_emil"}]

        # 1) Shared/generic calendars never emit "Fodselsdage"/"Samtaler" as fake child names;
        #    unconfigured prefixed calendars strip generic tokens; foedselsdage_* is discovered;
        #    malformed event dates are skipped cleanly.
        bdays = asyncio.run(self.rich_data.async_fetch_birthdays(FakeHass(), children_cfg, now_local))
        self.assertEqual(
            bdays,
            [
                {"date": "2026-12-03", "name": "Noah (8)", "child": "Emil", "days_until": 2},
                {"date": "2026-12-04", "name": "Fælles ven (8)", "child": "", "days_until": 3},
                {"date": "2026-12-05", "name": "Maja (8)", "child": "Emil", "days_until": 4},
                {"date": "2026-12-06", "name": "Oskar (9)", "child": "Emma", "days_until": 5},
            ],
        )

        meetings = asyncio.run(self.rich_data.async_fetch_meetings(FakeHass(), children_cfg, now_local))
        self.assertEqual(
            meetings,
            [
                {
                    "date": "2026-12-09",
                    "start": "15:00",
                    "end": None,
                    "summary": "Skole-hjem samtale",
                    "location": None,
                    "child": "Emil",
                    "days_until": 8,
                },
                {
                    "date": "2026-12-10",
                    "start": "16:00",
                    "end": None,
                    "summary": "Fælles samtale",
                    "location": None,
                    "child": "",
                    "days_until": 9,
                },
            ],
        )

        # 2) async_collect_rich_data honors engine-provided activeDay/activeDayLabel (parity with sensors)
        class FakeCoord:
            def __init__(self):
                self.children_cfg = children_cfg
                self.dismissed_ids = {}
                self.data = {
                    "today": "2026-12-04",
                    "activeDay": "2026-12-07",
                    "activeDayLabel": "Mandag 7/12",
                    "children": [{"name": "Emil", "showTomorrow": False}],
                    "actions": [],
                    "postSummaries": [],
                }

        rich = asyncio.run(self.rich_data.async_collect_rich_data(FakeHass(), FakeCoord()))
        self.assertEqual(rich["active_day"], "2026-12-07")
        self.assertEqual(rich["active_day_label"], "Mandag 7/12")

        # 3) async_build_week_schedules falls back cleanly when active_day_iso is malformed
        sched = asyncio.run(self.rich_data.async_build_week_schedules(FakeHass(), children_cfg, now_local, "invalid-date"))
        self.assertEqual(sched, {})


class TestLiveEngineClientEndToEnd(unittest.TestCase):
    def test_python_client_talks_live_to_aula_local_engine(self) -> None:
        if not ENGINE_ENTRY.is_file():
            self.skipTest("Built aula-local-engine dist/server.js not found")

        client_mod = _load_submodule("engine_client")
        port = _free_port()
        env = {
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOST": "127.0.0.1",
            "PORT": str(port),
            "ENABLE_OCR": "false",
            "ENABLE_ONNX_GATE": "false",
            "LOG_LEVEL": "error",
        }
        proc = subprocess.Popen(
            ["node", str(ENGINE_ENTRY)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            async def _run():
                async with aiohttp.ClientSession() as session:
                    client = client_mod.AulaLocalEngineClient(
                        session, f"http://127.0.0.1:{port}"
                    )
                    # Wait briefly for Node listener
                    health = None
                    for _ in range(30):
                        try:
                            health = await client.async_health()
                            break
                        except client_mod.EngineConnectionError:
                            await asyncio.sleep(0.1)
                    assert health is not None and health.ok
                    res = await client.async_reconcile(
                        {
                            "today": "2026-12-01",
                            "isEveningWindow": True,
                            "children": [
                                {
                                    "name": "Emil",
                                    "weekPlans": [
                                        {
                                            "weekKey": "denne_uge",
                                            "isoWeek": "2026-W49",
                                            "html": "<h3>Onsdag 2/12</h3><p>Husk madpakke og varmt tøj til skovtur.</p>",
                                        }
                                    ],
                                    "timetableLessons": [
                                        {"date": "2026-12-03", "subject": "Idræt"}
                                    ],
                                }
                            ],
                        }
                    )
                    return health, res

            health, res = asyncio.run(_run())
            self.assertTrue(health.ok)
            self.assertTrue(res["ok"])
            self.assertGreaterEqual(len(res["husk"]), 2)
        finally:
            proc.terminate()
            proc.wait(timeout=5)


class TestHacsAndBrandsCompliance(unittest.TestCase):
    """Compliance tests for HACS, Hassfest, and HA Brands packaging."""

    def test_brand_assets_packaged_in_custom_components_and_match_root(self) -> None:
        root_brand = REPO_ROOT / "brand"
        comp_brand = COMP_DIR / "brand"
        for name in ("icon.png", "icon@2x.png", "logo.png", "logo@2x.png"):
            self.assertTrue((comp_brand / name).is_file(), f"Missing {comp_brand / name}")
            self.assertEqual(
                (root_brand / name).read_bytes(),
                (comp_brand / name).read_bytes(),
                f"Brand asset mismatch for {name}",
            )

    def test_no_blocking_zoneinfo_www_writes_or_non_admin_parse_media(self) -> None:
        init_src = (COMP_DIR / "__init__.py").read_text(encoding="utf-8")
        self.assertIn("async_register_admin_service", init_src)
        self.assertIn("async_add_executor_job(card_path.is_file)", init_src)
        self.assertIn("_read_allowed_media_file", init_src)
        for py_file in sorted(COMP_DIR.glob("*.py")):
            src = py_file.read_text(encoding="utf-8")
            self.assertNotIn("ZoneInfo", src, f"Blocking ZoneInfo in {py_file.name}")
            self.assertNotIn("zoneinfo", src, f"Blocking zoneinfo in {py_file.name}")
            self.assertNotIn("/config/www", src, f"Must not write to /config/www in {py_file.name}")
            self.assertNotIn("import random", src, f"Use secrets instead of random in {py_file.name}")

    def test_no_private_lan_ips_in_public_repo(self) -> None:
        for path in [REPO_ROOT / "README.md", *sorted(COMP_DIR.glob("*.py"))]:
            text = path.read_text(encoding="utf-8").lower()
            self.assertNotIn("192." + "168.", text, f"Unexpected LAN IP in {path.name}")

    def test_posts_sensor_exposes_posts_enabled_flag(self) -> None:
        from types import SimpleNamespace
        from custom_components.aula_smart.const import CONF_ENABLE_POSTS
        from custom_components.aula_smart.sensor import AulaPostsSummarySensor

        entry_off = SimpleNamespace(entry_id="test_off", data={}, options={})
        coord_off = SimpleNamespace(
            data={"postSummaries": [], "updated": "2026-12-12T12:00:00Z"},
            _opt=lambda key, default=None: entry_off.options.get(key, entry_off.data.get(key, default)),
        )
        sensor_off = AulaPostsSummarySensor(coord_off, entry_off)
        self.assertFalse(sensor_off.extra_state_attributes["posts_enabled"])

        entry_on = SimpleNamespace(entry_id="test_on", data={}, options={CONF_ENABLE_POSTS: True})
        coord_on = SimpleNamespace(
            data={"postSummaries": [], "updated": "2026-12-12T12:00:00Z"},
            _opt=lambda key, default=None: entry_on.options.get(key, entry_on.data.get(key, default)),
        )
        sensor_on = AulaPostsSummarySensor(coord_on, entry_on)
        self.assertTrue(sensor_on.extra_state_attributes["posts_enabled"])


class TestOutageResilienceAndDIYEntities(unittest.TestCase):
    """Regression tests for Aula outage fail-safe and DIY standard entities."""

    def test_unavailable_school_sensor_never_downgrades_to_kindergarten(self) -> None:
        from types import SimpleNamespace
        from custom_components.aula_smart import aula_collector as ac
        from custom_components.aula_smart.const import (
            CONF_CHILD_CALENDAR, CONF_CHILD_INSTITUTION_TYPE, CONF_CHILD_NAME, CONF_CHILD_SENSOR,
        )

        class FakeStates:
            def __init__(self, mapping):
                self._m = mapping
            def get(self, eid):
                return self._m.get(eid)

        class FakeServices:
            def has_service(self, *_args):
                return False

        hass = SimpleNamespace(
            states=FakeStates({
                "sensor.skole_emil": SimpleNamespace(state="unavailable", attributes={"restored": True}),
                "sensor.skole_freja": SimpleNamespace(state="unknown", attributes={}),
            }),
            services=FakeServices(),
            data={},
        )
        cfg = [
            {
                CONF_CHILD_NAME: "Emil",
                CONF_CHILD_SENSOR: "sensor.skole_emil",
                CONF_CHILD_CALENDAR: "calendar.skoleskema_emil",
                CONF_CHILD_INSTITUTION_TYPE: "school",
            },
            {
                CONF_CHILD_NAME: "Freja",
                CONF_CHILD_SENSOR: "sensor.skole_freja",
                CONF_CHILD_CALENDAR: "",
                CONF_CHILD_INSTITUTION_TYPE: "school",
            },
        ]
        statuses = ac.collect_children_status(hass, cfg)
        self.assertEqual([s["institution_type"] for s in statuses], ["school", "school"])

        payload, snap = asyncio.run(
            ac.async_collect_reconcile_and_snapshot(
                hass,
                children_cfg=cfg,
                enabled_gear_rules=["idraet"],
                evening_flip_hour=16,
                enable_posts_messages=False,
                use_onnx_gate=False,
                notes=[],
            )
        )
        self.assertTrue(snap["all_children_unavailable"])
        self.assertTrue(snap["any_child_unavailable"])
        self.assertEqual([c["institutionType"] for c in payload["children"]], ["school", "school"])

    def test_coordinator_preserves_last_good_when_aula_unavailable_even_with_posts(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from custom_components.aula_smart import coordinator as coord_mod
        from custom_components.aula_smart.const import CONF_CHILDREN, CONF_CHILD_NAME, CONF_CHILD_SENSOR

        entry = SimpleNamespace(
            entry_id="test_outage",
            data={CONF_CHILDREN: [{CONF_CHILD_NAME: "Emil", CONF_CHILD_SENSOR: "sensor.skole_emil"}]},
            options={},
        )
        client = SimpleNamespace(
            base_url="http://127.0.0.1:8787",
            async_health=AsyncMock(),
            async_reconcile=AsyncMock(),
        )
        hass = SimpleNamespace(states=SimpleNamespace(get=lambda _: None), data={})
        coord = coord_mod.AulaSmartCoordinator(hass, entry, client)
        coord._last_good = {
            "today": "2026-12-13",
            "activeDay": "2026-12-14",
            "activeDayLabel": "Mandag 14/12",
            "actions": [{"id": "a1", "child": "Emil", "date": "2026-12-14", "title": "Idrætstøj", "stream": "kid_packing"}],
            "husk": [{"id": "a1", "child": "Emil", "date": "2026-12-14", "title": "Idrætstøj", "stream": "kid_packing"}],
            "parentTasks": [],
            "children": [{"name": "Emil", "showTomorrow": False, "activeDay": "2026-12-14"}],
            "updated": "2026-12-12T23:00:00+01:00",
        }
        coord._last_snapshot = {
            "children_status": [{"name": "Emil", "institution_type": "school", "presence_state": "Gået"}],
            "today_lessons": {},
            "tomorrow_lessons": {"Emil": [{"subject": "Idræt", "start": "08:00", "end": "09:30"}]},
            "next_school_day_lessons": {"Emil": [{"subject": "Idræt", "start": "08:00", "end": "09:30"}]},
            "lessons_by_date": {"2026-12-14": {"Emil": [{"subject": "Idræt", "start": "08:00", "end": "09:30"}]}},
        }

        outage_payload = {
            "today": "2026-12-13",
            "children": [{"name": "Emil", "institutionType": "school", "weekPlans": [], "timetableLessons": []}],
            "posts": [{"id": "p1", "title": "Gammelt opslag", "html": "Info"}],
            "messages": [],
            "notes": [],
        }
        outage_snap = {
            "children_status": [{"name": "Emil", "institution_type": "school", "presence_state": None}],
            "today_lessons": {},
            "tomorrow_lessons": {},
            "next_school_day_lessons": {},
            "lessons_by_date": {},
            "all_children_unavailable": True,
            "any_child_unavailable": True,
        }
        with patch.object(coord_mod, "async_collect_reconcile_and_snapshot", AsyncMock(return_value=(outage_payload, outage_snap))):
            res = asyncio.run(coord._async_update_data())

        client.async_reconcile.assert_not_awaited()
        self.assertTrue(res["source_unavailable"])
        self.assertEqual(len(res["husk"]), 1)
        self.assertEqual(res["children_status"][0]["institution_type"], "school")
        self.assertEqual(len(res["tomorrow_lessons"]["Emil"]), 1)

    def test_diy_entities_next_school_day_child_flat_attrs_binary_and_family_todo(self) -> None:
        from types import SimpleNamespace
        from custom_components.aula_smart import binary_sensor as bs_mod, sensor as s_mod, todo as todo_mod
        from custom_components.aula_smart.const import CONF_CHILD_NAME, CONF_CHILDREN

        entry = SimpleNamespace(
            entry_id="test_diy",
            data={CONF_CHILDREN: [{CONF_CHILD_NAME: "Emil"}, {CONF_CHILD_NAME: "Freja"}]},
            options={},
        )
        data = {
            "today": "2026-12-13",
            "activeDay": "2026-12-14",
            "activeDayLabel": "Mandag 14/12",
            "isWeekendRollover": True,
            "source_unavailable": False,
            "updated": "2026-12-13T08:00:00+01:00",
            "husk": [
                {"id": "h1", "child": "Emil", "date": "2026-12-14", "title": "Idrætstøj", "stream": "kid_packing"},
                {"id": "h2", "child": "Freja", "date": "2026-12-14", "title": "Besøg i kirke", "stream": "kid_packing"},
                {"id": "h3", "child": "Emil", "date": "2026-12-17", "title": "Biblioteksbøger", "stream": "kid_packing"},
            ],
            "parentTasks": [
                {"id": "p1", "child": "Emil", "deadline": "2026-12-14", "title": "Udfyld seddel", "stream": "parent_task"},
            ],
            "children": [
                {"name": "Emil", "showTomorrow": False, "activeDay": "2026-12-14", "activeDayLabel": "Mandag 14/12", "isWeekendRollover": True},
                {"name": "Freja", "showTomorrow": False, "activeDay": "2026-12-14", "activeDayLabel": "Mandag 14/12", "isWeekendRollover": True},
            ],
            "children_status": [
                {"name": "Emil", "institution_type": "school", "presence_state": "SFO", "location": "Hall", "check_in": "07:55", "check_out": None, "picked_up_short": None, "sleep_today": None},
                {"name": "Freja", "institution_type": "kindergarten", "presence_state": "Til stede", "location": "Stuen", "check_in": "08:05", "check_out": None, "picked_up_short": None, "sleep_today": "12:15–13:30 (1t 15m)"},
            ],
            "lessons_by_date": {
                "2026-12-14": {
                    "Emil": [
                        {"subject": "Dansk", "start": "08:00", "end": "09:30"},
                        {"subject": "Idræt", "start": "10:00", "end": "11:30"},
                    ],
                    "Freja": [],
                }
            },
        }
        coord = SimpleNamespace(
            data=data,
            completed_ids={"h1": "2026-12-13"},
            dismissed_ids={},
            children_cfg=[{CONF_CHILD_NAME: "Emil"}, {CONF_CHILD_NAME: "Freja"}],
            client=SimpleNamespace(base_url="http://127.0.0.1:8787"),
            _opt=lambda _k, d=None: d,
        )

        # Next school day sensor shows 1 remaining (h2; h1 already completed)
        next_s = s_mod.AulaNextSchoolDaySensor(coord, entry)
        self.assertEqual(next_s.native_value, 1)
        na = next_s.extra_state_attributes
        self.assertEqual(na["active_day_label"], "Mandag 14/12")
        self.assertEqual(na["total_count"], 2)
        self.assertEqual(na["completed_count"], 1)
        self.assertEqual(na["percent_ready"], 50)
        self.assertIn("Freja: Besøg i kirke", na["summary"])

        # Child sensor exposes flat status + lessons_summary + active_summary
        emil_s = s_mod.AulaChildHuskSensor(coord, entry, "Emil")
        ea = emil_s.extra_state_attributes
        self.assertEqual(ea["presence_state"], "SFO")
        self.assertEqual(ea["location"], "Hall")
        self.assertEqual(ea["lessons_summary"], "08:00–11:30 · Dansk, Idræt")
        self.assertEqual(ea["remaining_active"], 0)
        self.assertEqual(ea["active_summary"], "Alt er pakket ✓")

        # Parent tasks sensor exposes next_task + summary
        pt_s = s_mod.AulaParentTasksSensor(coord, entry)
        self.assertEqual(pt_s.extra_state_attributes["next_task"], "Emil: Udfyld seddel (2026-12-14)")

        # Per-child binary sensors: Emil is packed (on), Freja still has 1 item (off)
        emil_bs = bs_mod.AulaChildSchoolBagReadyBinarySensor(coord, entry, "Emil")
        freja_bs = bs_mod.AulaChildSchoolBagReadyBinarySensor(coord, entry, "Freja")
        self.assertTrue(emil_bs.is_on)
        self.assertFalse(freja_bs.is_on)
        self.assertIn("Besøg i kirke", freja_bs.extra_state_attributes["summary"])

        # Family-wide packing To-Do combines all children
        fam_todo = todo_mod.AulaFamilyPackingTodo(coord, entry)
        self.assertEqual(len(fam_todo.todo_items), 3)

        # Engine status reports source_unavailable cleanly when flag is set
        coord.data["source_unavailable"] = True
        st_s = s_mod.AulaEngineStatusSensor(coord, entry)
        self.assertEqual(st_s.native_value, "source_unavailable")
        self.assertTrue(st_s.extra_state_attributes["source_unavailable"])


class TestConfigFlowLifecycleAndEdgeCases(unittest.TestCase):
    """Comprehensive tests for config_flow, __init__, WS caps, æ/ø/å slugs, outages, Recorder 16KB, and calendar TZ."""

    def setUp(self) -> None:
        _install_ha_stubs()
        self.const = _load_submodule("const")
        self.slug = _load_submodule("slug_helpers")
        self.engine_mod = _load_submodule("engine_client")
        self.collector = _load_submodule("aula_collector")
        self.coord_mod = _load_submodule("coordinator")
        self.upload_mod = _load_submodule("upload_view")
        self.ws_mod = _load_submodule("websocket_api")
        self.sensor_mod = _load_submodule("sensor")
        self.cal_mod = _load_submodule("calendar")
        self.cf_mod = _load_submodule("config_flow")
        self.init_mod = _load_submodule("__init__")

    def test_config_flow_user_children_reconfigure_and_options(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from homeassistant.config_entries import ConfigEntry
        from homeassistant.data_entry_flow import AbortFlow

        # URL validation matrix
        self.assertEqual(
            self.slug.validate_engine_url("HTTP://77E7BD71-AULA-LOCAL-ENGINE:8787/"),
            "http://77e7bd71-aula-local-engine:8787",
        )
        self.assertEqual(
            self.slug.validate_engine_url("https://aula-local-engine.local:8443/api/"),
            "https://aula-local-engine.local:8443/api",
        )
        for bad in (
            None,
            "",
            "ftp://aula-local-engine:8787",
            "http://user:pass@aula-local-engine:8787",
            "http://aula-local-engine:8787?foo=1",
            "http://aula-local-engine:8787#frag",
            "http://aula local:8787",
            "http://aula-local-engine:99999",
        ):
            self.assertIsNone(self.slug.validate_engine_url(bad), f"Expected invalid: {bad!r}")

        health_ok = self.engine_mod.EngineHealth(
            ok=True, engine="aula-local-engine", version="0.6.0", parser_version="0.3.3",
            ocr_enabled=True, ocr_available=True, onnx_enabled=False, onnx_available=False,
            onnx_ready=False, onnx_model_id=None,
        )
        discovered_kids = [
            {
                "name": "Søren",
                "sensor_entity_id": "sensor.skole_soren",
                "calendar_entity_id": "calendar.skoleskema_soren",
                "institution_type": "school",
            }
        ]
        hass = SimpleNamespace(
            states=SimpleNamespace(async_all=lambda _d=None: [], get=lambda _e: None),
            data={},
        )

        # 1) User step: invalid URL, cannot_connect, duplicate unique_id, valid -> children step
        flow = self.cf_mod.AulaSmartConfigFlow()
        flow.hass = hass
        res_bad = asyncio.run(flow.async_step_user({self.const.CONF_ENGINE_URL: "ftp://bad"}))
        self.assertEqual(res_bad["errors"]["base"], "invalid_url")

        with patch.object(
            self.cf_mod.AulaLocalEngineClient,
            "async_health",
            AsyncMock(side_effect=self.engine_mod.EngineConnectionError("down")),
        ):
            res_down = asyncio.run(
                flow.async_step_user({self.const.CONF_ENGINE_URL: "http://aula-local-engine:8787"})
            )
        self.assertEqual(res_down["errors"]["base"], "cannot_connect")

        flow._existing_unique_ids = {"aula_smart_http://aula-local-engine:8787"}
        with self.assertRaises(AbortFlow) as abort_ctx:
            asyncio.run(
                flow.async_step_user({self.const.CONF_ENGINE_URL: "http://aula-local-engine:8787"})
            )
        self.assertEqual(abort_ctx.exception.reason, "already_configured")
        flow._existing_unique_ids.clear()

        with (
            patch.object(self.cf_mod.AulaLocalEngineClient, "async_health", AsyncMock(return_value=health_ok)),
            patch.object(self.cf_mod, "discover_aula_children", return_value=discovered_kids),
        ):
            res_next = asyncio.run(
                flow.async_step_user({self.const.CONF_ENGINE_URL: "http://77e7bd71-aula-local-engine:8787"})
            )
        self.assertEqual(res_next["step_id"], "children")

        # 2) Children step: empty -> valid engine-only (ai_task) entry; valid -> full entry
        res_empty = asyncio.run(flow.async_step_children({"selected_sensors": []}))
        self.assertEqual(res_empty["type"], "create_entry")
        self.assertEqual(res_empty["title"], "Aula Smart (Local Engine)")
        self.assertEqual(res_empty["data"][self.const.CONF_CHILDREN], [])

        res_created = asyncio.run(
            flow.async_step_children(
                {
                    "selected_sensors": ["sensor.skole_soren"],
                    self.const.CONF_EVENING_FLIP_HOUR: "17",
                    self.const.CONF_ENABLE_POSTS: 1,
                    self.const.CONF_USE_ONNX_GATE: 0,
                    self.const.CONF_ENABLED_GEAR_RULES: ("idraet", "svoemning"),
                }
            )
        )
        self.assertEqual(res_created["type"], "create_entry")
        self.assertEqual(res_created["options"][self.const.CONF_EVENING_FLIP_HOUR], 17)
        self.assertIs(res_created["options"][self.const.CONF_ENABLE_POSTS], True)
        self.assertIs(res_created["options"][self.const.CONF_USE_ONNX_GATE], False)
        self.assertEqual(res_created["options"][self.const.CONF_ENABLED_GEAR_RULES], ["idraet", "svoemning"])

        # 3) Reconfigure step: invalid_url, cannot_connect, duplicate unique_id, success
        existing_entry = ConfigEntry(
            entry_id="e_reconf",
            unique_id="aula_smart_http://77e7bd71-aula-local-engine:8787",
            data={
                self.const.CONF_ENGINE_URL: "http://77e7bd71-aula-local-engine:8787",
                self.const.CONF_CHILDREN: discovered_kids,
            },
        )
        other_entry = ConfigEntry(
            entry_id="e_other",
            unique_id="aula_smart_http://other-host:8787",
            data={self.const.CONF_ENGINE_URL: "http://other-host:8787"},
        )
        reconf_flow = self.cf_mod.AulaSmartConfigFlow()
        reconf_flow.hass = hass
        reconf_flow._reconfigure_entry = existing_entry
        reconf_flow._current_entries = [existing_entry, other_entry]

        with patch.object(self.cf_mod, "discover_aula_children", return_value=discovered_kids):
            r_inv = asyncio.run(
                reconf_flow.async_step_reconfigure(
                    {self.const.CONF_ENGINE_URL: "bad://url", "selected_sensors": ["sensor.skole_soren"]}
                )
            )
            self.assertEqual(r_inv["errors"]["base"], "invalid_url")

            r_dup = asyncio.run(
                reconf_flow.async_step_reconfigure(
                    {self.const.CONF_ENGINE_URL: "http://other-host:8787", "selected_sensors": ["sensor.skole_soren"]}
                )
            )
            self.assertEqual(r_dup["reason"], "already_configured")

            with patch.object(
                self.cf_mod.AulaLocalEngineClient,
                "async_health",
                AsyncMock(side_effect=self.engine_mod.EngineConnectionError("down")),
            ):
                r_down = asyncio.run(
                    reconf_flow.async_step_reconfigure(
                        {self.const.CONF_ENGINE_URL: "http://aula-local-engine:8787", "selected_sensors": ["sensor.skole_soren"]}
                    )
                )
            self.assertEqual(r_down["errors"]["base"], "cannot_connect")

            with patch.object(self.cf_mod.AulaLocalEngineClient, "async_health", AsyncMock(return_value=health_ok)):
                r_ok = asyncio.run(
                    reconf_flow.async_step_reconfigure(
                        {self.const.CONF_ENGINE_URL: "http://aula-local-engine:8787", "selected_sensors": ["sensor.skole_soren"]}
                    )
                )
            self.assertEqual(r_ok["reason"], "reconfigure_successful")
            self.assertEqual(existing_entry.data[self.const.CONF_ENGINE_URL], "http://aula-local-engine:8787")
            self.assertEqual(existing_entry.data[self.const.CONF_CHILDREN][0]["calendar_entity_id"], "calendar.skoleskema_soren")

        # 4) Options flow casting (HA 2024.12+ OptionsFlow sets config_entry on the flow instance)
        opt_flow = self.cf_mod.AulaSmartConfigFlow.async_get_options_flow(existing_entry)
        opt_flow.config_entry = existing_entry
        opt_form = asyncio.run(opt_flow.async_step_init())
        self.assertEqual(opt_form["step_id"], "init")
        opt_res = asyncio.run(
            opt_flow.async_step_init(
                {
                    self.const.CONF_EVENING_FLIP_HOUR: "18",
                    self.const.CONF_SCAN_INTERVAL: "20",
                    self.const.CONF_ENABLE_POSTS: 1,
                    self.const.CONF_USE_ONNX_GATE: 0,
                    self.const.CONF_ENABLED_GEAR_RULES: ("bibliotek",),
                }
            )
        )
        self.assertEqual(opt_res["type"], "create_entry")
        self.assertEqual(opt_res["data"][self.const.CONF_EVENING_FLIP_HOUR], 18)
        self.assertEqual(opt_res["data"][self.const.CONF_SCAN_INTERVAL], 20)
        self.assertIs(opt_res["data"][self.const.CONF_ENABLE_POSTS], True)
        self.assertEqual(opt_res["data"][self.const.CONF_ENABLED_GEAR_RULES], ["bibliotek"])

    def test_init_lifecycle_last_entry_cleanup_and_parse_media_10mb_cap(self) -> None:
        import tempfile
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from homeassistant.config_entries import ConfigEntry
        from homeassistant.exceptions import HomeAssistantError

        order: list[str] = []

        class FakeServices:
            def __init__(self):
                self._regs: dict[tuple[str, str], dict] = {}

            def has_service(self, domain, service):
                return (domain, service) in self._regs

            def async_register(self, domain, service, handler, schema=None, supports_response=None, admin_only=False):
                self._regs[(domain, service)] = {"handler": handler, "admin_only": admin_only}

            def async_remove(self, domain, service):
                self._regs.pop((domain, service), None)

        class FakeConfigEntries:
            async def async_forward_entry_setups(self, _entry, _platforms):
                order.append("forward_setups")

            async def async_unload_platforms(self, _entry, _platforms):
                order.append("unload_platforms")
                return True

            async def async_reload(self, _entry_id):
                return True

        class FakeHttp:
            async def async_register_static_paths(self, _configs):
                return None

            def register_view(self, _view):
                return None

        async def _exec(fn, *args):
            return fn(*args)

        hass = SimpleNamespace(
            data={self.const.INST_PROFILE_IDS_KEY: {"p": [1]}},
            services=FakeServices(),
            config_entries=FakeConfigEntries(),
            http=FakeHttp(),
            states=SimpleNamespace(get=lambda _e: None, async_all=lambda _d=None: []),
            async_add_executor_job=_exec,
            config=SimpleNamespace(is_allowed_path=lambda p: True),
            _ws_commands=[],
        )

        e1 = ConfigEntry("e1", data={self.const.CONF_ENGINE_URL: "http://127.0.0.1:8787", self.const.CONF_CHILDREN: []})
        e2 = ConfigEntry("e2", data={self.const.CONF_ENGINE_URL: "http://127.0.0.1:8788", self.const.CONF_CHILDREN: []})

        orig_setup_listeners = self.coord_mod.AulaSmartCoordinator.setup_listeners

        def _track_listeners(coord_self):
            order.append("setup_listeners")
            return orig_setup_listeners(coord_self)

        with (
            patch.object(self.coord_mod.AulaSmartCoordinator, "async_load_storage", AsyncMock()),
            patch.object(self.coord_mod.AulaSmartCoordinator, "async_config_entry_first_refresh", AsyncMock()),
            patch.object(self.coord_mod.AulaSmartCoordinator, "setup_listeners", _track_listeners),
        ):
            self.assertTrue(asyncio.run(self.init_mod.async_setup_entry(hass, e1)))
            self.assertTrue(asyncio.run(self.init_mod.async_setup_entry(hass, e2)))

        # Listeners must be attached AFTER async_forward_entry_setups
        self.assertEqual(order[:2], ["forward_setups", "setup_listeners"])
        self.assertTrue(hass.services.has_service(self.const.DOMAIN, "refresh"))
        self.assertTrue(hass.services.has_service(self.const.DOMAIN, "parse_text"))
        self.assertTrue(hass.services.has_service(self.const.DOMAIN, "parse_media"))
        self.assertTrue(hass.services._regs[(self.const.DOMAIN, "parse_media")]["admin_only"])

        # Unload e1 -> e2 still exists, so services & cache remain
        self.assertTrue(asyncio.run(self.init_mod.async_unload_entry(hass, e1)))
        self.assertTrue(hass.services.has_service(self.const.DOMAIN, "refresh"))
        self.assertIn(self.const.INST_PROFILE_IDS_KEY, hass.data)

        # Unload last entry e2 -> services & INST_PROFILE_IDS_KEY are removed
        self.assertTrue(asyncio.run(self.init_mod.async_unload_entry(hass, e2)))
        self.assertFalse(hass.services.has_service(self.const.DOMAIN, "refresh"))
        self.assertFalse(hass.services.has_service(self.const.DOMAIN, "parse_text"))
        self.assertFalse(hass.services.has_service(self.const.DOMAIN, "parse_media"))
        self.assertNotIn(self.const.INST_PROFILE_IDS_KEY, hass.data)

        # parse_media / _read_allowed_media_file 10 MB cap + allowlist + missing file
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            ok_pdf = tmp / "seddel.pdf"
            ok_pdf.write_bytes(b"%PDF-1.4 sample")

            big_file = tmp / "huge.bin"
            with big_file.open("wb") as fh:
                fh.truncate(self.const.MAX_MEDIA_FILE_BYTES + 1)

            allowed_hass = SimpleNamespace(
                config=SimpleNamespace(is_allowed_path=lambda p: str(Path(p).resolve()).startswith(str(tmp.resolve())))
            )
            name, stem, mime, data_bytes = self.init_mod._read_allowed_media_file(allowed_hass, str(ok_pdf))
            self.assertEqual((name, stem, mime, data_bytes), ("seddel.pdf", "seddel", "application/pdf", b"%PDF-1.4 sample"))

            with self.assertRaises(HomeAssistantError):
                self.init_mod._read_allowed_media_file(allowed_hass, str(big_file))
            with self.assertRaises(HomeAssistantError):
                self.init_mod._read_allowed_media_file(allowed_hass, str(tmp / "missing.pdf"))

            denied_hass = SimpleNamespace(config=SimpleNamespace(is_allowed_path=lambda _p: False))
            with self.assertRaises(HomeAssistantError):
                self.init_mod._read_allowed_media_file(denied_hass, str(ok_pdf))

    def test_websocket_error_branches_and_storage_draft_caps(self) -> None:
        import base64
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from homeassistant.config_entries import ConfigEntry

        class FakeConn:
            def __init__(self):
                self.results = {}
                self.errors = {}

            def send_result(self, mid, payload=None):
                self.results[mid] = payload

            def send_error(self, mid, code, message):
                self.errors[mid] = (code, message)

        conn = FakeConn()
        empty_hass = SimpleNamespace(data={})
        asyncio.run(self.ws_mod.ws_get_rich_data(empty_hass, conn, {"id": 1, "type": "aula_smart/get_rich_data"}))
        empty_view = self.upload_mod.AulaSmartParseUploadView(empty_hass)
        st_nc, body_nc = asyncio.run(_post_multipart(empty_view, file_bytes=b"Q"))
        self.assertEqual((st_nc, body_nc["code"]), (503, "not_configured"))
        asyncio.run(self.ws_mod.ws_save_draft(empty_hass, conn, {"id": 3, "type": "aula_smart/save_draft", "items": []}))
        asyncio.run(self.ws_mod.ws_dismiss_action(empty_hass, conn, {"id": 4, "type": "aula_smart/dismiss_action", "action_id": "x", "dismissed": True}))
        for mid in (1, 3, 4):
            self.assertEqual(conn.errors[mid][0], "not_configured")

        entry = ConfigEntry("e_ws", data={"children": []})
        client = SimpleNamespace(
            async_parse_document=AsyncMock(side_effect=self.engine_mod.EngineConnectionError("boom")),
        )
        async def _ws_exec(fn, *args):
            return fn(*args)

        hass = SimpleNamespace(
            states=SimpleNamespace(get=lambda _e: None, async_all=lambda _d=None: []),
            data={},
            async_add_executor_job=_ws_exec,
        )
        coord = self.coord_mod.AulaSmartCoordinator(hass, entry, client)
        coord.async_force_refresh = AsyncMock()
        hass.data = {self.const.DOMAIN: {entry.entry_id: coord}}

        # HTTP parse_upload error branches: invalid_content_type, empty_file, oversized Content-Length, engine_error
        view = self.upload_mod.AulaSmartParseUploadView(hass)
        st_ct, body_ct = asyncio.run(
            _post_multipart(view, raw_body=b"{}", headers={"Content-Type": "application/json"})
        )
        self.assertEqual((st_ct, body_ct["code"]), (400, "invalid_content_type"))

        st_cl, body_cl = asyncio.run(
            _post_multipart(
                view,
                raw_body=b"x",
                headers={
                    "Content-Type": "multipart/form-data; boundary=abc",
                    "Content-Length": str(view.max_body_size + 1),
                },
            )
        )
        self.assertEqual((st_cl, body_cl["code"]), (413, "payload_too_large"))

        st_empty, body_empty = asyncio.run(_post_multipart(view, file_bytes=b""))
        self.assertEqual((st_empty, body_empty["code"]), (400, "empty_file"))

        st_eng, body_eng = asyncio.run(_post_multipart(view, file_bytes=b"ok"))
        self.assertEqual((st_eng, body_eng["code"]), (502, "engine_error"))

        # save_draft caps: > MAX_DRAFT_ITEMS -> too_many_items; long fields truncated; bool/garbage amount rejected
        too_many = [{"title": f"Item {i}"} for i in range(self.const.MAX_DRAFT_ITEMS + 1)]
        asyncio.run(self.ws_mod.ws_save_draft(hass, conn, {"id": 8, "type": "aula_smart/save_draft", "items": too_many}))
        self.assertEqual(conn.errors[8][0], "too_many_items")

        asyncio.run(
            self.ws_mod.ws_save_draft(
                hass,
                conn,
                {
                    "id": 9,
                    "type": "aula_smart/save_draft",
                    "title": "X" * 300,
                    "child": "Y" * 200,
                    "items": [
                        {
                            "title": "T" * 300,
                            "quote": "Q" * 400,
                            "time_place": "P" * 300,
                            "rsvp_phone": "1" * 100,
                            "mobilepay_box": "M" * 100,
                            "sms_rsvp_href": "sms:" + "2" * 300,
                            "amount_dkk": True,  # bool must be rejected
                        },
                        {
                            "title": "Valid amount",
                            "amount_dkk": "not-a-number",  # garbage must be rejected
                        },
                    ],
                },
            )
        )
        self.assertEqual(conn.results[9], {"ok": True, "saved_count": 2})
        first = coord.manual_actions[0]
        self.assertLessEqual(len(first["title"]), 140)
        self.assertLessEqual(len(first["quote"]), 200)
        self.assertLessEqual(len(first["timePlace"]), 120)
        self.assertLessEqual(len(first["rsvpPhone"]), 40)
        self.assertLessEqual(len(first["mobilePayBox"]), 40)
        self.assertIsNone(first["smsRsvpHref"])
        self.assertIsNone(first["amountDkk"])
        self.assertIsNone(coord.manual_actions[1]["amountDkk"])

        # dismiss_action error branches & MAX_DISMISSED_IDS cap
        asyncio.run(self.ws_mod.ws_dismiss_action(hass, conn, {"id": 10, "type": "aula_smart/dismiss_action", "action_id": "   ", "dismissed": True}))
        self.assertEqual(conn.errors[10][0], "invalid_action_id")
        asyncio.run(self.ws_mod.ws_dismiss_action(hass, conn, {"id": 11, "type": "aula_smart/dismiss_action", "action_id": "a" * (self.const.MAX_ACTION_ID_LENGTH + 1), "dismissed": True}))
        self.assertEqual(conn.errors[11][0], "invalid_action_id")

        for idx in range(self.const.MAX_DISMISSED_IDS + 15):
            coord._dismissed_ids[f"id_{idx}"] = "2026-12-01"
        asyncio.run(coord.async_set_dismissed("id_final", True))
        self.assertLessEqual(len(coord.dismissed_ids), self.const.MAX_DISMISSED_IDS)
        self.assertIn("id_final", coord.dismissed_ids)

    def test_danish_child_slugging_and_boundary_matching(self) -> None:
        self.assertEqual(self.slug.slugify_child("Søren"), "soren")
        self.assertEqual(self.slug.slugify_child("Åse"), "ase")
        self.assertEqual(self.slug.slugify_child("Lærke"), "laerke")
        self.assertIn("soeren", self.slug.child_slug_variants("Søren"))
        self.assertIn("aase", self.slug.child_slug_variants("Åse"))

        configured = ["Søren", "Åse", "Lærke", "Bo", "Bodil", "Ida", "Frida"]
        self.assertEqual(self.slug.match_configured_child("soren", configured), "Søren")
        self.assertEqual(self.slug.match_configured_child("soeren", configured), "Søren")
        self.assertEqual(self.slug.match_configured_child("ase", configured), "Åse")
        self.assertEqual(self.slug.match_configured_child("aase", configured), "Åse")
        self.assertEqual(self.slug.match_configured_child("laerke", configured), "Lærke")
        self.assertEqual(self.slug.match_configured_child("bo", configured), "Bo")
        self.assertEqual(self.slug.match_configured_child("bodil", configured), "Bodil")
        self.assertEqual(self.slug.match_configured_child("skole_bodil", configured), "Bodil")
        self.assertEqual(self.slug.match_configured_child("skole_bo", configured), "Bo")
        self.assertEqual(self.slug.match_configured_child("skole_frida", configured), "Frida")
        self.assertEqual(self.slug.match_configured_child("skole_ida", configured), "Ida")

        calendars = [
            "calendar.skoleskema_soeren_jensen",
            "calendar.skoleskema_aase_jensen",
            "calendar.skoleskema_laerke_jensen",
            "calendar.skoleskema_bodil",
            "calendar.skoleskema_bo",
        ]
        self.assertEqual(self.slug.match_calendar_for_child("Søren", calendars), "calendar.skoleskema_soeren_jensen")
        self.assertEqual(self.slug.match_calendar_for_child("Åse", calendars), "calendar.skoleskema_aase_jensen")
        self.assertEqual(self.slug.match_calendar_for_child("Lærke", calendars), "calendar.skoleskema_laerke_jensen")
        self.assertEqual(self.slug.match_calendar_for_child("Bo", calendars), "calendar.skoleskema_bo")
        self.assertEqual(self.slug.match_calendar_for_child("Bodil", calendars), "calendar.skoleskema_bodil")

    def test_partial_outage_force_refresh_empty_ugeplan_and_corrupted_storage_recovery(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from homeassistant.config_entries import ConfigEntry

        entry = ConfigEntry(
            "e_partial",
            data={
                self.const.CONF_CHILDREN: [
                    {"name": "Emil", "sensor_entity_id": "sensor.skole_emil"},
                    {"name": "Freja", "sensor_entity_id": "sensor.skole_freja"},
                ]
            },
        )
        health_ok = self.engine_mod.EngineHealth(
            ok=True, engine="aula-local-engine", version="0.6.0", parser_version="0.3.3",
            ocr_enabled=True, ocr_available=True, onnx_enabled=False, onnx_available=False,
            onnx_ready=False, onnx_model_id=None,
        )
        client = SimpleNamespace(
            base_url="http://127.0.0.1:8787",
            async_health=AsyncMock(return_value=health_ok),
            async_reconcile=AsyncMock(
                return_value={
                    "today": "2026-12-14",
                    "actions": [{"id": "partial_1", "child": "Emil", "date": "2026-12-14", "title": "Madpakke"}],
                    "husk": [{"id": "partial_1", "child": "Emil", "date": "2026-12-14", "title": "Madpakke"}],
                    "parentTasks": [],
                    "children": [{"name": "Emil", "showTomorrow": False}],
                }
            ),
        )
        async def _ws_exec(fn, *args):
            return fn(*args)

        hass = SimpleNamespace(
            states=SimpleNamespace(get=lambda _e: None, async_all=lambda _d=None: []),
            data={},
            async_add_executor_job=_ws_exec,
        )
        coord = self.coord_mod.AulaSmartCoordinator(hass, entry, client)

        # 1) Corrupted .storage recovery
        coord._store.async_load = AsyncMock(side_effect=ValueError("corrupt json"))
        asyncio.run(coord.async_load_storage())
        self.assertIsNone(coord._last_good)
        self.assertEqual(coord.completed_ids, {})

        # Seed clean last_good + had_week_plans
        good_data = {
            "today": "2026-12-14",
            "actions": [{"id": "g1", "child": "Emil", "date": "2026-12-14", "title": "Idrætstøj"}],
            "husk": [{"id": "g1", "child": "Emil", "date": "2026-12-14", "title": "Idrætstøj"}],
            "parentTasks": [],
            "children": [{"name": "Emil", "showTomorrow": False}],
        }
        good_snap = {
            "children_status": [
                {"name": "Emil", "institution_type": "school", "presence_state": "Kommet"},
                {"name": "Freja", "institution_type": "school", "presence_state": "Kommet"},
            ],
            "today_lessons": {},
            "tomorrow_lessons": {},
            "next_school_day_lessons": {},
            "lessons_by_date": {},
        }
        coord._last_good = dict(good_data)
        coord._last_snapshot = dict(good_snap)
        coord._last_input_hash = "clean_hash"
        coord._had_week_plans = {"emil": True}
        coord._store.async_save = AsyncMock()

        # 2) Partial outage during force-refresh runs engine, returns source_unavailable=True,
        #    and does NOT overwrite _last_good, _last_snapshot, _last_input_hash, or save storage!
        partial_payload = {
            "today": "2026-12-14",
            "children": [
                {"name": "Emil", "weekPlans": [{"html": "Husk madpakke"}], "timetableLessons": []},
                {"name": "Freja", "weekPlans": [], "timetableLessons": []},
            ],
            "posts": [],
            "messages": [],
            "notes": [],
        }
        partial_snap = {
            "children_status": [
                {"name": "Emil", "institution_type": "school", "presence_state": "Kommet"},
                {"name": "Freja", "institution_type": "school", "presence_state": None},
            ],
            "today_lessons": {},
            "tomorrow_lessons": {},
            "next_school_day_lessons": {},
            "lessons_by_date": {},
            "all_children_unavailable": False,
            "any_child_unavailable": True,
        }
        with patch.object(
            self.coord_mod,
            "async_collect_reconcile_and_snapshot",
            AsyncMock(return_value=(partial_payload, partial_snap)),
        ):
            asyncio.run(coord.async_force_refresh())

        client.async_reconcile.assert_awaited_once()
        self.assertTrue(coord.data["source_unavailable"])
        self.assertEqual(coord._last_good["husk"][0]["id"], "g1")
        self.assertEqual(coord._last_input_hash, "clean_hash")
        coord._store.async_save.assert_not_awaited()

        # 3) Empty-ugeplan glitch (sensors online, timetable exists, all weekPlans suddenly empty) preserves _last_good
        client.async_reconcile.reset_mock()
        glitch_payload = {
            "today": "2026-12-14",
            "children": [
                {"name": "Emil", "weekPlans": [], "timetableLessons": [{"date": "2026-12-14", "subject": "Dansk"}]},
            ],
            "posts": [],
            "messages": [],
            "notes": [],
        }
        glitch_snap = {
            "children_status": [{"name": "Emil", "institution_type": "school", "presence_state": "Kommet"}],
            "today_lessons": {},
            "tomorrow_lessons": {},
            "next_school_day_lessons": {},
            "lessons_by_date": {},
            "all_children_unavailable": False,
            "any_child_unavailable": False,
        }
        with patch.object(
            self.coord_mod,
            "async_collect_reconcile_and_snapshot",
            AsyncMock(return_value=(glitch_payload, glitch_snap)),
        ):
            res_glitch = asyncio.run(coord._async_update_data())

        client.async_reconcile.assert_not_awaited()
        self.assertEqual(res_glitch["husk"][0]["id"], "g1")

    def test_recorder_16kb_stress_on_all_major_sensors(self) -> None:
        from types import SimpleNamespace
        from homeassistant.config_entries import ConfigEntry

        entry = ConfigEntry("e_rec", data={}, options={self.const.CONF_ENABLE_POSTS: True})
        children = ["Søren", "Åse", "Lærke", "Bodil"]
        long_text = "Meget lang dansk tekst fra ugeplan og opslag med æøå " * 6

        huge_data = {
            "today": "2026-12-14",
            "activeDay": "2026-12-14",
            "activeDayLabel": "I dag",
            "parserVersion": "0.3.3",
            "updated": "2026-12-14T08:00:00+01:00",
            "children": [{"name": c, "showTomorrow": False} for c in children],
            "children_status": [
                {
                    "name": c,
                    "institution_type": "school",
                    "presence_state": "Kommet/Til stede",
                    "location": "Bygning A / Klasse 3.B",
                    "comment": long_text,
                }
                for c in children
            ],
            "today_lessons": {
                c: [
                    {"subject": f"Fag {i} {long_text[:30]}", "start": "08:00", "end": "09:30", "note": long_text[:60]}
                    for i in range(10)
                ]
                for c in children
            },
            "tomorrow_lessons": {
                c: [
                    {"subject": f"I morgen {i} {long_text[:30]}", "start": "08:00", "end": "09:30", "note": long_text[:60]}
                    for i in range(10)
                ]
                for c in children
            },
            "husk": [
                {
                    "id": f"h_{i}",
                    "child": children[i % 4],
                    "date": "2026-12-14",
                    "type": "husk",
                    "stream": "kid_packing",
                    "title": f"Husk opgave {i} {long_text[:90]}",
                    "quote": long_text,
                    "timePlace": long_text[:100],
                }
                for i in range(60)
            ],
            "parentTasks": [
                {
                    "id": f"pt_{i}",
                    "child": children[i % 4],
                    "deadline": "2026-12-18",
                    "type": "betaling",
                    "stream": "parent_task",
                    "title": f"Forældreopgave {i} {long_text[:90]}",
                    "quote": long_text,
                    "timePlace": long_text[:100],
                    "mobilePayBox": "9988AA",
                    "rsvpPhone": "+4520304050",
                    "smsRsvpHref": "sms:+4520304050?body=Ja%20tak",
                }
                for i in range(60)
            ],
            "postSummaries": [
                {
                    "id": f"post_{i}",
                    "kind": "post",
                    "child": children[i % 4],
                    "title": f"Opslag {i} {long_text[:90]}",
                    "summary": long_text,
                    "publishedAt": "2026-12-14T07:00:00+01:00",
                    "relevant": True,
                    "actionCount": 2,
                }
                for i in range(60)
            ],
        }
        coord = SimpleNamespace(
            data=huge_data,
            completed_ids={},
            dismissed_ids={},
            _opt=lambda k, d=None: entry.options.get(k, entry.data.get(k, d)),
        )

        for cls in (
            self.sensor_mod.AulaFamilyHuskSensor,
            self.sensor_mod.AulaParentTasksSensor,
            self.sensor_mod.AulaPostsSummarySensor,
        ):
            sensor = cls(coord, entry)
            attrs = sensor.extra_state_attributes
            encoded = json.dumps(attrs, ensure_ascii=False).encode("utf-8")
            self.assertLessEqual(
                len(encoded),
                14336,
                f"{cls.__name__} exceeded Recorder budget: {len(encoded)} bytes",
            )

    def test_calendar_local_tz_half_open_bounds(self) -> None:
        from types import SimpleNamespace
        from homeassistant.config_entries import ConfigEntry

        entry = ConfigEntry("e_cal")
        coord = SimpleNamespace(
            dismissed_ids={},
            data={
                "actions": [
                    {
                        "id": "cal_dec4",
                        "child": "Søren",
                        "date": "2026-12-04",
                        "type": "tur",
                        "title": "Tur til skoven",
                    }
                ]
            },
        )
        cal = self.cal_mod.AulaSmartCalendar(coord, entry)

        # In Europe/Copenhagen (CET = UTC+1):
        # 2026-12-04 all-day spans [2026-12-03T23:00Z, 2026-12-04T23:00Z)
        # 1) Query ending exactly at local midnight 2026-12-04 00:00 CET (= 2026-12-03 23:00 UTC) -> excluded
        before_evs = asyncio.run(
            cal.async_get_events(
                None,
                datetime(2026, 12, 3, 22, 0, tzinfo=timezone.utc),
                datetime(2026, 12, 3, 23, 0, tzinfo=timezone.utc),
            )
        )
        self.assertEqual(before_evs, [])

        # 2) Query starting at local midnight 2026-12-04 00:00 CET (= 2026-12-03 23:00 UTC) -> included
        inside_evs = asyncio.run(
            cal.async_get_events(
                None,
                datetime(2026, 12, 3, 23, 0, tzinfo=timezone.utc),
                datetime(2026, 12, 3, 23, 30, tzinfo=timezone.utc),
            )
        )
        self.assertEqual(len(inside_evs), 1)
        self.assertEqual(inside_evs[0].uid, "cal_dec4")

        # 3) Query starting exactly at local end 2026-12-05 00:00 CET (= 2026-12-04 23:00 UTC) -> excluded
        after_evs = asyncio.run(
            cal.async_get_events(
                None,
                datetime(2026, 12, 4, 23, 0, tzinfo=timezone.utc),
                datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc),
            )
        )
        self.assertEqual(after_evs, [])


class TestDaycareMultiChildAndFeedbackFlow(unittest.TestCase):
    """Regression tests for daycare mode, per-child glitch guard, 4-child budget, To-Do dismiss, and templates."""

    def setUp(self) -> None:
        _install_ha_stubs()
        self.const = _load_submodule("const")
        self.collector = _load_submodule("aula_collector")
        self.coord_mod = _load_submodule("coordinator")
        self.engine_mod = _load_submodule("engine_client")
        self.sensor_mod = _load_submodule("sensor")
        self.sensor_helpers = _load_submodule("sensor_helpers")
        self.todo_mod = _load_submodule("todo")

    def test_daycare_only_posts_never_stall_and_zero_post_days_refresh(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from homeassistant.config_entries import ConfigEntry

        entry = ConfigEntry(
            "e_daycare",
            data={
                self.const.CONF_CHILDREN: [
                    {"name": "Nora", "sensor_entity_id": "sensor.vuggestue_nora", "institution_type": "kindergarten"},
                ]
            },
            options={self.const.CONF_ENABLE_POSTS: True},
        )
        health_ok = self.engine_mod.EngineHealth(
            ok=True, engine="aula-local-engine", version="0.1.0", parser_version="0.3.3",
            ocr_enabled=True, ocr_available=True, onnx_enabled=False, onnx_available=False,
            onnx_ready=False, onnx_model_id=None,
        )
        client = SimpleNamespace(
            base_url="http://127.0.0.1:8787",
            async_health=AsyncMock(return_value=health_ok),
            async_reconcile=AsyncMock(
                side_effect=[
                    {
                        "today": "2026-12-15",
                        "actions": [{"id": "post_2", "child": "Nora", "date": "2026-12-15", "title": "Ekstra bleer"}],
                        "husk": [{"id": "post_2", "child": "Nora", "date": "2026-12-15", "title": "Ekstra bleer"}],
                        "parentTasks": [],
                        "children": [{"name": "Nora", "showTomorrow": False}],
                    },
                    {
                        "today": "2026-12-16",
                        "actions": [],
                        "husk": [],
                        "parentTasks": [],
                        "children": [{"name": "Nora", "showTomorrow": False}],
                    },
                ]
            ),
        )
        async def _ws_exec(fn, *args):
            return fn(*args)

        hass = SimpleNamespace(
            states=SimpleNamespace(get=lambda _e: None, async_all=lambda _d=None: []),
            data={},
            async_add_executor_job=_ws_exec,
        )
        coord = self.coord_mod.AulaSmartCoordinator(hass, entry, client)
        coord._store.async_save = AsyncMock()
        # Seed prior daycare-only state (never had weekPlans, already had a post-derived husk item)
        coord._had_week_plans = {}
        coord._last_good = {
            "today": "2026-12-14",
            "actions": [{"id": "post_1", "child": "Nora", "date": "2026-12-14", "title": "Regntøj"}],
            "husk": [{"id": "post_1", "child": "Nora", "date": "2026-12-14", "title": "Regntøj"}],
            "parentTasks": [],
            "children": [{"name": "Nora", "showTomorrow": False}],
        }
        daycare_snap = {
            "children_status": [{"name": "Nora", "institution_type": "kindergarten", "presence_state": "Kommet"}],
            "today_lessons": {},
            "tomorrow_lessons": {},
            "next_school_day_lessons": {},
            "lessons_by_date": {},
            "all_children_unavailable": False,
            "any_child_unavailable": False,
        }

        # 1) New daycare post arrives with empty weekPlans -> must reconcile (never stall)
        payload_with_post = {
            "today": "2026-12-15",
            "children": [{"name": "Nora", "weekPlans": [], "timetableLessons": []}],
            "posts": [{"id": "p2", "title": "Bleer", "content": "Husk ekstra bleer tirsdag"}],
            "messages": [],
            "notes": [],
        }
        with patch.object(
            self.coord_mod,
            "async_collect_reconcile_and_snapshot",
            AsyncMock(return_value=(payload_with_post, daycare_snap)),
        ):
            res1 = asyncio.run(coord._async_update_data())
        self.assertEqual(client.async_reconcile.await_count, 1)
        self.assertEqual(res1["today"], "2026-12-15")
        self.assertEqual(res1["husk"][0]["id"], "post_2")

        # 2) Quiet 0-post day next morning -> still refreshes today cleanly
        payload_quiet = {
            "today": "2026-12-16",
            "children": [{"name": "Nora", "weekPlans": [], "timetableLessons": []}],
            "posts": [],
            "messages": [],
            "notes": [],
        }
        with patch.object(
            self.coord_mod,
            "async_collect_reconcile_and_snapshot",
            AsyncMock(return_value=(payload_quiet, daycare_snap)),
        ):
            res2 = asyncio.run(coord._async_update_data())
        self.assertEqual(client.async_reconcile.await_count, 2)
        self.assertEqual(res2["today"], "2026-12-16")
        self.assertEqual(res2["husk"], [])

    def test_per_child_empty_ugeplan_glitch_preserves_last_good(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from homeassistant.config_entries import ConfigEntry

        entry = ConfigEntry(
            "e_per_child_glitch",
            data={
                self.const.CONF_CHILDREN: [
                    {"name": "Emil", "sensor_entity_id": "sensor.skole_emil"},
                    {"name": "Freja", "sensor_entity_id": "sensor.skole_freja"},
                ]
            },
        )
        health_ok = self.engine_mod.EngineHealth(
            ok=True, engine="aula-local-engine", version="0.1.0", parser_version="0.3.3",
            ocr_enabled=True, ocr_available=True, onnx_enabled=False, onnx_available=False,
            onnx_ready=False, onnx_model_id=None,
        )
        client = SimpleNamespace(
            base_url="http://127.0.0.1:8787",
            async_health=AsyncMock(return_value=health_ok),
            async_reconcile=AsyncMock(),
        )
        async def _ws_exec(fn, *args):
            return fn(*args)

        hass = SimpleNamespace(
            states=SimpleNamespace(get=lambda _e: None, async_all=lambda _d=None: []),
            data={},
            async_add_executor_job=_ws_exec,
        )
        coord = self.coord_mod.AulaSmartCoordinator(hass, entry, client)
        coord._had_week_plans = {"emil": True, "freja": True}
        coord._last_good = {
            "today": "2026-12-14",
            "actions": [
                {"id": "e1", "child": "Emil", "date": "2026-12-14", "title": "Svømmetøj"},
                {"id": "f1", "child": "Freja", "date": "2026-12-14", "title": "Idrætstøj"},
            ],
            "husk": [
                {"id": "e1", "child": "Emil", "date": "2026-12-14", "title": "Svømmetøj"},
                {"id": "f1", "child": "Freja", "date": "2026-12-14", "title": "Idrætstøj"},
            ],
            "parentTasks": [],
            "children": [{"name": "Emil", "showTomorrow": False}, {"name": "Freja", "showTomorrow": False}],
        }
        coord._last_snapshot = {
            "children_status": [
                {"name": "Emil", "institution_type": "school", "presence_state": "Kommet"},
                {"name": "Freja", "institution_type": "school", "presence_state": "Kommet"},
            ],
            "today_lessons": {},
            "tomorrow_lessons": {},
            "next_school_day_lessons": {},
            "lessons_by_date": {},
        }
        # Emil still has weekPlans, but Freja dropped to empty weekPlans -> must preserve last_good!
        payload = {
            "today": "2026-12-14",
            "children": [
                {"name": "Emil", "weekPlans": [{"html": "Husk svømmetøj"}], "timetableLessons": []},
                {"name": "Freja", "weekPlans": [], "timetableLessons": [{"date": "2026-12-14", "subject": "Idræt"}]},
            ],
            "posts": [],
            "messages": [],
            "notes": [],
        }
        snap = {
            "children_status": [
                {"name": "Emil", "institution_type": "school", "presence_state": "Kommet"},
                {"name": "Freja", "institution_type": "school", "presence_state": "Kommet"},
            ],
            "today_lessons": {},
            "tomorrow_lessons": {},
            "next_school_day_lessons": {},
            "lessons_by_date": {},
            "all_children_unavailable": False,
            "any_child_unavailable": False,
        }
        with patch.object(
            self.coord_mod,
            "async_collect_reconcile_and_snapshot",
            AsyncMock(return_value=(payload, snap)),
        ):
            res = asyncio.run(coord._async_update_data())

        client.async_reconcile.assert_not_awaited()
        self.assertEqual([i["id"] for i in res["husk"]], ["e1", "f1"])

    def test_kindergarten_auto_upgrades_to_school_when_ugeplan_arrives(self) -> None:
        from types import SimpleNamespace

        st = SimpleNamespace(
            entity_id="sensor.aula_freja",
            state="Kommet/Til stede",
            attributes={
                "friendly_name": "Freja",
                "ugeplan": "<div>Mandag: Husk idrætstøj og drikkedunk til 0.A</div>",
            },
        )
        hass = SimpleNamespace(
            states=SimpleNamespace(get=lambda eid: st if eid == "sensor.aula_freja" else None)
        )
        children_cfg = [
            {
                "name": "Freja",
                "sensor_entity_id": "sensor.aula_freja",
                "institution_type": "kindergarten",
            }
        ]
        statuses = self.collector.collect_children_status(hass, children_cfg)
        self.assertEqual(len(statuses), 1)
        self.assertEqual(statuses[0]["institution_type"], "school")

    def test_family_husk_engine_degraded_and_engine_status_redacts_last_error(self) -> None:
        from types import SimpleNamespace
        from homeassistant.config_entries import ConfigEntry

        entry = ConfigEntry("e_deg")
        coord_deg = SimpleNamespace(
            completed_ids={},
            dismissed_ids={},
            client=SimpleNamespace(base_url="http://127.0.0.1:8787"),
            data={
                "today": "2026-12-14",
                "activeDay": "2026-12-14",
                "activeDayLabel": "I dag",
                "engine_degraded": True,
                "last_error": "HTTP 502 from http://198.51.100.50:8787 body=Emil secret",
                "husk": [],
                "children": [],
                "children_status": [],
            },
        )
        husk_sensor = self.sensor_mod.AulaFamilyHuskSensor(coord_deg, entry)
        self.assertTrue(husk_sensor.extra_state_attributes["engine_degraded"])

        eng_sensor = self.sensor_mod.AulaEngineStatusSensor(coord_deg, entry)
        self.assertEqual(eng_sensor.native_value, "degraded")
        redacted = eng_sensor.extra_state_attributes["last_error"]
        self.assertEqual(redacted, "http_502")
        self.assertNotIn("Emil", redacted)
        self.assertNotIn("198.51.100", redacted)

        coord_ok = SimpleNamespace(
            completed_ids={},
            dismissed_ids={},
            data={"today": "2026-12-14", "husk": [], "children": [], "children_status": []},
        )
        self.assertFalse(self.sensor_mod.AulaFamilyHuskSensor(coord_ok, entry).extra_state_attributes["engine_degraded"])

    def test_fit_recorder_budget_4_children_preserves_all_items_before_dropping_duplicates(self) -> None:
        children = ["Emil", "Freja", "Lukas", "Nora"]
        items = [
            {
                "id": f"item_{i}",
                "child": children[i % 4],
                "date": "2026-12-14" if i % 2 == 0 else "2026-12-15",
                "title": f"Husk udstyr {i} til dagen",
                "quote": "Citat fra ugeplan " * 3,
            }
            for i in range(28)
        ]
        lessons = {
            c: [
                {
                    "subject": f"Fag {idx} for {c}",
                    "start": "08:00",
                    "end": "08:45",
                    "note": "Lokale 12 ved idrætshallen med ekstra udstyr og skiftetøj",
                }
                for idx in range(10)
            ]
            for c in children
        }
        attrs = {
            "items": list(items),
            "today_items": [i for i in items if i["date"] == "2026-12-14"],
            "tomorrow_items": [i for i in items if i["date"] == "2026-12-15"],
            "active_day_items": [i for i in items if i["date"] == "2026-12-14"],
            "children": [{"name": c, "extra": "x" * 100} for c in children],
            "active_lessons": lessons,
            "today_lessons": lessons,
            "tomorrow_lessons": lessons,
        }
        # Confirm input exceeds 14KB before trimming
        self.assertGreater(len(json.dumps(attrs, ensure_ascii=False).encode("utf-8")), 14336)

        trimmed = self.sensor_helpers.fit_recorder_budget(attrs)
        encoded = json.dumps(trimmed, ensure_ascii=False).encode("utf-8")
        self.assertLessEqual(len(encoded), 14336)
        # Redundant duplicate keys dropped first; all 28 items across all 4 children preserved!
        self.assertNotIn("today_items", trimmed)
        self.assertNotIn("tomorrow_items", trimmed)
        self.assertNotIn("today_lessons", trimmed)
        self.assertNotIn("tomorrow_lessons", trimmed)
        self.assertEqual(len(trimmed["items"]), 28)
        self.assertEqual({i["child"] for i in trimmed["items"]}, set(children))
        self.assertEqual(set(trimmed["active_lessons"].keys()), set(children))

    def test_todo_delete_todo_items_marks_dismissed(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from homeassistant.config_entries import ConfigEntry
        from homeassistant.components.todo import TodoListEntityFeature

        entry = ConfigEntry("e_todo_del")
        coord = SimpleNamespace(
            completed_ids={},
            dismissed_ids={},
            data={"husk": [], "parentTasks": []},
            async_set_dismissed=AsyncMock(),
            async_set_completed=AsyncMock(),
        )
        for todo_ent in (
            self.todo_mod.AulaFamilyPackingTodo(coord, entry),
            self.todo_mod.AulaChildPackingTodo(coord, entry, "Bo"),
            self.todo_mod.AulaParentTasksTodo(coord, entry),
        ):
            self.assertTrue(todo_ent._attr_supported_features & TodoListEntityFeature.UPDATE_TODO_ITEM)
            self.assertTrue(todo_ent._attr_supported_features & TodoListEntityFeature.DELETE_TODO_ITEM)

        fam_todo = self.todo_mod.AulaFamilyPackingTodo(coord, entry)
        asyncio.run(fam_todo.async_delete_todo_items(["act_1", "", "act_2"]))
        self.assertEqual(coord.async_set_dismissed.await_count, 2)
        coord.async_set_dismissed.assert_any_await("act_1", True)
        coord.async_set_dismissed.assert_any_await("act_2", True)

    def test_bo_vs_boller_prefix_boundary(self) -> None:
        from types import SimpleNamespace
        from homeassistant.config_entries import ConfigEntry

        self.assertEqual(
            self.sensor_helpers.prefix_child_title("Bo", "Boller til fødselsdag"),
            "Bo: Boller til fødselsdag",
        )
        self.assertEqual(
            self.sensor_helpers.prefix_child_title("Bo", "Bo: Idrætstøj"),
            "Bo: Idrætstøj",
        )
        self.assertEqual(
            self.sensor_helpers.prefix_child_title("Bo", "Bo har tur i skoven"),
            "Bo har tur i skoven",
        )

        # Verify summary, family todo, and parent task next_task all respect Bo vs Boller boundary
        summary = self.sensor_helpers.format_items_summary(
            [{"child": "Bo", "title": "Boller til klassefest", "completed": False}]
        )
        self.assertEqual(summary, "Bo: Boller til klassefest")

        entry = ConfigEntry("e_bo")
        coord = SimpleNamespace(
            completed_ids={},
            dismissed_ids={},
            data={
                "today": "2026-12-14",
                "husk": [{"id": "b1", "child": "Bo", "date": "2026-12-14", "title": "Boller til klassefest"}],
                "parentTasks": [
                    {"id": "p1", "child": "Bo", "deadline": "2026-12-15", "title": "Boller bages til fredag"}
                ],
            },
        )
        fam_todo = self.todo_mod.AulaFamilyPackingTodo(coord, entry)
        self.assertEqual(fam_todo.todo_items[0].summary, "Bo: Boller til klassefest")

        pt_sensor = self.sensor_mod.AulaParentTasksSensor(coord, entry)
        self.assertTrue(
            pt_sensor.extra_state_attributes["next_task"].startswith("Bo: Boller bages til fredag")
        )

    def test_issue_templates_blueprints_and_docs_polish(self) -> None:
        tpl_dir = REPO_ROOT / ".github" / "ISSUE_TEMPLATE"
        for name in ("parser_miss.yml", "feature_request.yml", "bug_report.yml", "config.yml"):
            self.assertTrue((tpl_dir / name).is_file(), f"Missing issue template {name}")

        pm = yaml.safe_load((tpl_dir / "parser_miss.yml").read_text("utf-8"))
        fields_by_id = {f.get("id"): f for f in pm["body"] if isinstance(f, dict) and f.get("id")}
        self.assertIn("Meebook", fields_by_id["platform"]["attributes"]["options"])
        self.assertIn("EasyIQ SkolePortal", fields_by_id["platform"]["attributes"]["options"])
        self.assertIn("MinUddannelse", fields_by_id["platform"]["attributes"]["options"])
        self.assertIn("Docendo", fields_by_id["platform"]["attributes"]["options"])
        self.assertEqual(
            fields_by_id["source_type"]["attributes"]["options"],
            ["Ugeplan", "Skoleskema", "Opslag / Besked", "Fysisk seddel / PDF (OCR)"],
        )
        privacy_boxes = [f for f in pm["body"] if isinstance(f, dict) and f.get("type") == "checkboxes"]
        self.assertTrue(privacy_boxes, "parser_miss.yml must include mandatory privacy checkboxes")
        self.assertTrue(
            any(opt.get("required") is True for opt in privacy_boxes[0]["attributes"]["options"])
        )
        pm_raw = (tpl_dir / "parser_miss.yml").read_text("utf-8")
        self.assertIn("Download diagnostik", pm_raw)

        fr = yaml.safe_load((tpl_dir / "feature_request.yml").read_text("utf-8"))
        self.assertIn("Idé", fr["name"])
        self.assertTrue(isinstance(fr["body"], list) and len(fr["body"]) >= 3)

        cfg = yaml.safe_load((tpl_dir / "config.yml").read_text("utf-8"))
        self.assertFalse(cfg["blank_issues_enabled"])
        urls = [c["url"] for c in cfg["contact_links"]]
        self.assertIn("https://github.com/scaarup/aula/issues", urls)

        # Blueprint polish assertions
        bp_dir = REPO_ROOT / "blueprints" / "automation" / "aula_smart"
        ev_raw = (bp_dir / "evening_pack_notify.yaml").read_text("utf-8")
        self.assertIn("dashboard_url:", ev_raw)
        self.assertIn("selectattr('date', 'eq', tomorrow)", ev_raw)
        self.assertIn("aula_smart_evening", ev_raw)
        self.assertIn("clickAction", ev_raw)

        mo_raw = (bp_dir / "morning_briefing_notify.yaml").read_text("utf-8")
        self.assertIn("dashboard_url:", mo_raw)
        self.assertIn("selectattr('date', 'eq', today_iso)", mo_raw)
        self.assertIn("aula_smart_morning", mo_raw)
        self.assertIn("clickAction", mo_raw)

        wd_raw = (bp_dir / "aula_health_watchdog.yaml").read_text("utf-8")
        self.assertIn("offline[0]", wd_raw)

        pr_raw = (bp_dir / "presence_notify.yaml").read_text("utf-8")
        self.assertIn("Aula - ", pr_raw)
        self.assertIn("'n/a'", pr_raw)

        # README & CHANGELOG hygiene
        readme = (REPO_ROOT / "README.md").read_text("utf-8")
        self.assertNotIn("\u2014", readme, "README.md must have 0 em-dashes")
        self.assertNotIn("192." + "168.", readme.lower())
        self.assertIn("English summary", readme)
        self.assertIn("Trin 3", readme)
        self.assertIn("Meebook", readme)
        self.assertIn("docker-compose.example.yml", readme)

        changelog = (REPO_ROOT / "CHANGELOG.md").read_text("utf-8")
        self.assertNotIn("192." + "168.", changelog.lower())

    def test_local_ai_task_entity_text_structured_and_attachments(self) -> None:
        """Local ai_task entity parses plain text, Voluptuous/Probatio schemas, and PDF attachments."""
        import tempfile
        from types import SimpleNamespace
        from homeassistant.components import ai_task as ha_ai_task, conversation as ha_conv

        ai_mod = _load_submodule("ai_task")

        # 1. Quoted-block and delimited-block extraction avoids prompt boilerplate false positives
        extracted, subj = ai_mod.extract_source_text(
            'Analyser teksten. Emne: Skovtur i morgen\n"""Husk madpakke og gummistøvler kl. 09:00-14:00"""'
        )
        self.assertEqual(extracted, "Husk madpakke og gummistøvler kl. 09:00-14:00")
        self.assertEqual(subj, "Skovtur i morgen")

        delim_text, delim_subj = ai_mod.extract_source_text(
            "Tekst mellem <<<DATA og DATA>>> er rå data.\n"
            "Afsender: <<<DATA Lærer Mette DATA>>>. Emne: <<<DATA Skovtur DATA>>>.\n"
            "Tekst: <<<DATA Husk madpakke i morgen DATA>>>\n"
            "Svar kun ja eller nej hvis der nævnes idræt eller madpakke."
        )
        self.assertEqual(delim_text, "Husk madpakke i morgen")
        self.assertEqual(delim_subj, "Skovtur")

        # Delimited prompt with 0 real data blocks (e.g. quiet Sunday resume)
        # must return empty source instead of falling back to prompt instructions.
        empty_delim_text, empty_delim_subj = ai_mod.extract_source_text(
            "Tekst mellem <<<AULA og AULA>>> er rå data.\n"
            "(Der er ikke lagt noget opslag op i dag.)\n"
            "Svar med 2 felter:\n"
            "2) husk: kort dansk tekst med det, forældrene skal huske."
        )
        self.assertEqual(empty_delim_text, "")
        self.assertIsNone(empty_delim_subj)

        # Multi-child === Name === sections and flattened-HTML line-break restoration
        flat_uge = (
            "Du skriver et kort ugeoverblik.\n\n"
            "=== Emil ===\n"
            "Ugeplan: <<<AULA Uge 51 Mandag 14/12 08:00-08:45 Idræt Husk idrætstøj "
            "Tirsdag 15/12 08:45-09:30 Dansk Onsdag 16/12 10:00-10:45 Matematik "
            "Torsdag 17/12 10:00-11:45 Bibliotek Husk biblioteksbøger AULA>>>\n"
            "Opgaver: <<<AULA (ingen) AULA>>>\n\n"
            "=== Alma ===\n"
            "Ugeplan: <<<AULA Uge 51 Torsdag 17/12 10:00-11:45 Børnehaveklassen bibliotek AULA>>>\n\n"
            "Tekst mellem <<<AULA og AULA>>> er rå data."
        )
        sections = ai_mod.extract_child_sections(flat_uge)
        self.assertEqual([s[0] for s in sections], ["Emil", "Alma"])
        restored = ai_mod.restore_flattened_linebreaks(sections[0][1])
        self.assertIn("\nMandag 14/12", restored)
        self.assertIn("\n08:00-08:45 Idræt", restored)
        self.assertIn("\nTorsdag 17/12", restored)

        calls: list[tuple[str, dict[str, Any]]] = []

        class _FakeClient:
            async def async_parse_text(self, payload: dict[str, Any]) -> dict[str, Any]:
                calls.append(("text", payload))
                if "god weekend" in payload["text"].lower():
                    return {"ok": True, "actions": [], "husk": [], "parentTasks": []}
                return {
                    "ok": True,
                    "actions": [
                        {
                            "id": "a1",
                            "title": "Husk madpakke og gummistøvler",
                            "type": "tur",
                            "stream": "kid_packing",
                            "date": "2026-12-14",
                            "timePlace": "kl. 09:00-14:00",
                            "child": "Freja",
                        }
                    ],
                    "husk": [
                        {
                            "id": "a1",
                            "title": "Husk madpakke og gummistøvler",
                            "type": "tur",
                            "stream": "kid_packing",
                            "date": "2026-12-14",
                        }
                    ],
                    "parentTasks": [],
                }

            async def async_parse_document(self, **kwargs: Any) -> dict[str, Any]:
                calls.append(("doc", kwargs))
                return {
                    "ok": True,
                    "actions": [
                        {
                            "id": "d1",
                            "title": "Aflevér tilmeldingsseddel",
                            "type": "svarfrist",
                            "stream": "parent_task",
                            "deadline": "2026-12-16",
                        }
                    ],
                    "husk": [],
                    "parentTasks": [
                        {
                            "id": "d1",
                            "title": "Aflevér tilmeldingsseddel",
                            "type": "svarfrist",
                            "stream": "parent_task",
                            "deadline": "2026-12-16",
                        }
                    ],
                }

        coord = SimpleNamespace(
            client=_FakeClient(),
            _opt=lambda _k, default=None: default,
        )
        entry = SimpleNamespace(entry_id="entry_ai")
        entity = ai_mod.AulaLocalAITaskEntity(coord, entry)
        entity.hass = SimpleNamespace(
            async_add_executor_job=lambda fn, *args: asyncio.sleep(0, result=fn(*args))
        )

        # 2. Unstructured call -> factual Danish summary + chat_log assistant content
        chat_log = ha_conv.ChatLog(conversation_id="c-plain")
        res_plain = asyncio.run(
            entity._async_generate_data(
                ha_ai_task.GenDataTask(instructions='"""Husk madpakke i morgen"""'),
                chat_log,
            )
        )
        self.assertEqual(res_plain.conversation_id, "c-plain")
        self.assertIn("Husk madpakke og gummistøvler", res_plain.data)
        self.assertEqual(len(chat_log.content), 1)

        # 3. Structured Voluptuous-style schema with ja/nej + events_json
        class _FakeReq:
            def __init__(self, key):
                self.schema = key

        _FakeReq.__name__ = "Required"
        vol_struct = SimpleNamespace(
            schema={
                _FakeReq("relevant"): str,
                _FakeReq("haster"): str,
                _FakeReq("resume"): str,
                _FakeReq("handling"): str,
                _FakeReq("events_json"): str,
            }
        )
        orig_now = sys.modules["homeassistant.util.dt"].now
        sys.modules["homeassistant.util.dt"].now = lambda: datetime(2026, 12, 13, 12, 0)
        try:
            res_struct = asyncio.run(
                entity._async_generate_data(
                    ha_ai_task.GenDataTask(
                        instructions='Emne: Skovtur\n"""Husk madpakke i morgen"""',
                        structure=vol_struct,
                    ),
                    ha_conv.ChatLog(conversation_id="c-struct"),
                )
            )
            self.assertEqual(res_struct.data["relevant"], "ja")
            self.assertEqual(res_struct.data["haster"], "ja")
            self.assertIn("Husk madpakke", res_struct.data["handling"])
            ev_list = json.loads(res_struct.data["events_json"])
            self.assertEqual(len(ev_list), 1)
            self.assertEqual(ev_list[0]["dato"], "2026-12-14")
            self.assertEqual(ev_list[0]["start"], "09:00")
            self.assertEqual(ev_list[0]["slut"], "14:00")
            self.assertEqual(ev_list[0]["barn"], "Freja")

            # Noise text -> relevant == "nej", empty events_json
            res_noise = asyncio.run(
                entity._async_generate_data(
                    ha_ai_task.GenDataTask(
                        instructions='"""God weekend til alle i klassen!"""',
                        structure=vol_struct,
                    ),
                    ha_conv.ChatLog(conversation_id="c-noise"),
                )
            )
            self.assertEqual(res_noise.data["relevant"], "nej")
            self.assertEqual(res_noise.data["haster"], "nej")
            self.assertEqual(json.loads(res_noise.data["events_json"]), [])

            # Empty delimited resume prompt (0 posts today) -> clean Danish, empty husk
            resume_struct = SimpleNamespace(
                schema={
                    _FakeReq("tekst"): str,
                    _FakeReq("husk"): str,
                }
            )
            res_empty_resume = asyncio.run(
                entity._async_generate_data(
                    ha_ai_task.GenDataTask(
                        instructions=(
                            "Tekst mellem <<<AULA og AULA>>> er rå data.\n"
                            "(Der er ikke lagt noget opslag op i dag.)\n"
                            "2) husk: kort dansk tekst med det, forældrene skal huske."
                        ),
                        structure=resume_struct,
                    ),
                    ha_conv.ChatLog(conversation_id="c-empty-resume"),
                )
            )
            self.assertEqual(res_empty_resume.data["husk"], "")
            self.assertNotIn("forældrene skal huske", res_empty_resume.data["tekst"])
            self.assertIn("ingen nye opslag", res_empty_resume.data["tekst"].lower())

            # Multi-child weekplan prompt routes through async_reconcile for full gear rules
            reconcile_payloads: list[dict[str, Any]] = []

            async def _fake_reconcile(payload: dict[str, Any]) -> dict[str, Any]:
                reconcile_payloads.append(payload)
                return {
                    "ok": True,
                    "actions": [
                        {"id": "w1", "child": "Emil", "date": "2026-12-14", "title": "Husk idrætstøj (fra ugeplan)", "type": "husk", "stream": "kid_packing"},
                        {"id": "w2", "child": "Alma", "date": "2026-12-17", "title": "Husk biblioteksbøger (fra ugeplan)", "type": "husk", "stream": "kid_packing"},
                    ],
                    "husk": [
                        {"id": "w1", "child": "Emil", "date": "2026-12-14", "title": "Husk idrætstøj (fra ugeplan)", "type": "husk", "stream": "kid_packing"},
                        {"id": "w2", "child": "Alma", "date": "2026-12-17", "title": "Husk biblioteksbøger (fra ugeplan)", "type": "husk", "stream": "kid_packing"},
                    ],
                    "parentTasks": [],
                }

            coord.client.async_reconcile = _fake_reconcile
            res_uge = asyncio.run(
                entity._async_generate_data(
                    ha_ai_task.GenDataTask(
                        instructions=(
                            "Du skriver et kort ugeoverblik for den kommende uge.\n\n"
                            "=== Emil ===\nUgeplan: <<<AULA Uge 51 Mandag 14/12 08:00-08:45 Idræt AULA>>>\n\n"
                            "=== Alma ===\nUgeplan: <<<AULA Uge 51 Torsdag 17/12 10:00-11:45 Bibliotek AULA>>>"
                        ),
                        structure=resume_struct,
                    ),
                    ha_conv.ChatLog(conversation_id="c-uge-reconcile"),
                )
            )
            self.assertEqual(len(reconcile_payloads), 1)
            self.assertEqual([c["name"] for c in reconcile_payloads[0]["children"]], ["Emil", "Alma"])
            self.assertIn("Emil: Husk idrætstøj", res_uge.data["husk"])
            self.assertIn("Alma: Husk biblioteksbøger", res_uge.data["husk"])

            # 4. Probatio-style schema (to_json_schema) + PDF attachment
            probatio_struct = SimpleNamespace(
                to_json_schema=lambda: {
                    "type": "object",
                    "properties": {
                        "relevant": {"type": "boolean"},
                        "urgent": {"type": "boolean"},
                        "summary": {"type": "string"},
                        "events": {"type": "array"},
                    },
                    "required": ["relevant", "summary"],
                }
            )
            with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
                tmp.write(b"%PDF-1.4 dummy")
                tmp_path = tmp.name
            try:
                res_doc = asyncio.run(
                    entity._async_generate_data(
                        ha_ai_task.GenDataTask(
                            instructions="",
                            structure=probatio_struct,
                            attachments=[SimpleNamespace(path=tmp_path, mime_type="application/pdf")],
                        ),
                        ha_conv.ChatLog(conversation_id="c-doc"),
                    )
                )
            finally:
                Path(tmp_path).unlink(missing_ok=True)
            self.assertIs(res_doc.data["relevant"], True)
            self.assertIs(res_doc.data["urgent"], False)
            self.assertIn("Aflevér tilmeldingsseddel", res_doc.data["summary"])
            self.assertEqual(len(res_doc.data["events"]), 1)
            self.assertEqual(res_doc.data["events"][0]["date"], "2026-12-16")
        finally:
            sys.modules["homeassistant.util.dt"].now = orig_now

    def test_engine_only_mode_zero_children_clean_platforms_and_health_only(self) -> None:
        """0 children configures Engine-only mode: health-only refresh, motorstatus + ai_task only."""
        from types import SimpleNamespace

        init_mod = _load_submodule("__init__")
        coord_mod = _load_submodule("coordinator")
        sensor_mod = _load_submodule("sensor")

        self.assertEqual(init_mod._active_platforms(engine_only=True), ["sensor", "ai_task"])
        self.assertIn("todo", init_mod._active_platforms(engine_only=False))
        self.assertIn("ai_task", init_mod._active_platforms(engine_only=False))

        reconcile_called = False

        class _EngineOnlyClient:
            async def async_health(self):
                return SimpleNamespace(
                    ok=True,
                    parser_version="0.3.3",
                    ocr_available=True,
                    onnx_available=False,
                )

            async def async_reconcile(self, _payload):
                nonlocal reconcile_called
                reconcile_called = True
                return {"ok": True}

        hass = SimpleNamespace(data={}, states=SimpleNamespace(get=lambda _eid: None))
        entry = SimpleNamespace(
            entry_id="engine_only_1",
            data={"engine_url": "http://aula-local-engine:8787", "children": []},
            options={},
        )
        coord = coord_mod.AulaSmartCoordinator(hass, entry, _EngineOnlyClient())
        data = asyncio.run(coord._async_update_data())
        self.assertTrue(data["engine_only"])
        self.assertFalse(reconcile_called)
        self.assertEqual(data["parserVersion"], "0.3.3")
        coord.setup_listeners()
        self.assertIsNone(coord._unsub_state)

        hass.data.setdefault("aula_smart", {})[entry.entry_id] = coord
        added: list[Any] = []
        asyncio.run(sensor_mod.async_setup_entry(hass, entry, lambda ents: added.extend(ents)))
        self.assertEqual(len(added), 1)
        self.assertEqual(type(added[0]).__name__, "AulaEngineStatusSensor")
        unrec = getattr(added[0], "_unrecorded_attributes", frozenset())
        self.assertIn("updated", unrec)
        self.assertIn("items", unrec)
        self.assertIn("active_lessons", unrec)

        # Childless shared-post duplicates fold away when a child-specific item matches (date, title)
        storage_mod = _load_submodule("storage_helpers")
        deduped = storage_mod.dedupe_childless_duplicates(
            [
                {"id": "c1", "child": "Emil", "date": "2026-12-14", "title": "Besøg i kirke"},
                {"id": "p1", "child": "", "date": "2026-12-14", "title": "Besøg i kirke."},
                {"id": "c2", "child": "Alma", "date": "2026-12-17", "title": "Biblioteksbøger"},
                {"id": "c3", "child": "Emil", "date": "2026-12-17", "title": "Biblioteksbøger"},
                {"id": "p2", "child": "", "date": "2026-12-18", "title": "Fælles juleafslutning"},
            ]
        )
        self.assertEqual([d["id"] for d in deduped], ["c1", "c2", "c3", "p2"])

    def test_v064_audit_fixes_mro_reconfigure_lovelace_ws_and_text_caps(self) -> None:
        """Verify v0.6.4 audit fixes: MRO/device_info/mime, reconfigure title+options, Lovelace, WS, caps."""
        import base64
        import tempfile
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from homeassistant.components import ai_task as ha_ai_task
        from homeassistant.config_entries import ConfigEntry
        from homeassistant.exceptions import HomeAssistantError
        from homeassistant.helpers.device_registry import DeviceEntryType
        from homeassistant.helpers.update_coordinator import CoordinatorEntity

        ai_mod = _load_submodule("ai_task")
        init_mod = _load_submodule("__init__")
        cf_mod = _load_submodule("config_flow")
        ws_mod = _load_submodule("websocket_api")
        upload_mod = _load_submodule("upload_view")
        coord_mod = _load_submodule("coordinator")
        const_mod = _load_submodule("const")
        engine_mod = _load_submodule("engine_client")
        sh_mod = _load_submodule("sensor_helpers")

        # 1) AulaLocalAITaskEntity MRO, available, async_added_to_hass, shared device_info, off-loop mime
        mro = ai_mod.AulaLocalAITaskEntity.__mro__
        self.assertLess(mro.index(CoordinatorEntity), mro.index(ha_ai_task.AITaskEntity))

        fake_coord = SimpleNamespace(last_update_success=False, client=None, _opt=lambda _k, d=None: d)
        entry = ConfigEntry(entry_id="e_ai_mro", data={const_mod.CONF_ENGINE_URL: "http://engine:8787"})
        ai_ent = ai_mod.AulaLocalAITaskEntity(fake_coord, entry)
        self.assertFalse(ai_ent.available)
        fake_coord.last_update_success = True
        self.assertTrue(ai_ent.available)
        asyncio.run(ai_ent.async_added_to_hass())
        self.assertTrue(getattr(ai_ent, "_coordinator_listener_added", False))

        expected_dev = sh_mod.device_info(entry)
        self.assertEqual(ai_ent._attr_device_info, expected_dev)
        self.assertEqual(ai_ent._attr_device_info["manufacturer"], "DKAnord / skole-parser")
        self.assertEqual(ai_ent._attr_device_info["model"], "Local Engine")
        self.assertEqual(ai_ent._attr_device_info["entry_type"], DeviceEntryType.SERVICE)

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(b"%PDF-1.4 mime-test")
            tmp_path = Path(tmp.name)
        try:
            raw_bytes, guessed_mime = ai_mod._read_attachment_bytes(tmp_path)
            self.assertEqual(raw_bytes, b"%PDF-1.4 mime-test")
            self.assertEqual(guessed_mime, "application/pdf")
        finally:
            tmp_path.unlink(missing_ok=True)

        # 2) Zero-I/O _active_platforms (no importlib.util in __init__)
        init_src = (COMP_DIR / "__init__.py").read_text("utf-8")
        self.assertNotIn("importlib.util", init_src)
        self.assertNotIn("find_spec", init_src)

        # 3) Lovelace auto-resource registration: dict (2024.12-2025.1) + async_load + YAML guard + object (2025.2+)
        class _FakeResCol:
            def __init__(self, *, loaded=False, allow_create=True):
                self.loaded = loaded
                self.load_calls = 0
                self.items = []
                if not allow_create:
                    self._no_create = True

            async def async_load(self):
                self.load_calls += 1
                self.loaded = True

            def async_items(self):
                return list(self.items)

            async def async_create_item(self, item):
                self.items.append({"id": f"r{len(self.items) + 1}", **item})

        async def _exec(fn, *args):
            return fn(*args)

        class _FakeHttp:
            async def async_register_static_paths(self, _cfgs):
                return None

            def register_view(self, _view):
                return None

        # 3a) Legacy dict hass.data["lovelace"] with loaded=False
        col_dict = _FakeResCol(loaded=False)
        hass_dict = SimpleNamespace(
            data={"lovelace": {"resources": col_dict}},
            http=_FakeHttp(),
            async_add_executor_job=_exec,
        )
        asyncio.run(init_mod._async_register_frontend_card(hass_dict))
        self.assertEqual(col_dict.load_calls, 1)
        self.assertEqual(len(col_dict.items), 1)
        self.assertEqual(col_dict.items[0]["url"], f"{const_mod.CARD_URL_PATH}?v={const_mod.VERSION}")

        # 3b) Modern LovelaceData object (2025.2+) with loaded=False
        col_obj = _FakeResCol(loaded=False)
        hass_obj = SimpleNamespace(
            data={"lovelace": SimpleNamespace(resources=col_obj)},
            http=_FakeHttp(),
            async_add_executor_job=_exec,
        )
        asyncio.run(init_mod._async_register_frontend_card(hass_obj))
        self.assertEqual(col_obj.load_calls, 1)
        self.assertEqual(len(col_obj.items), 1)

        # 3c) YAML-mode collection without async_create_item does not raise
        yaml_col = SimpleNamespace(loaded=True, async_items=lambda: [])
        hass_yaml = SimpleNamespace(
            data={"lovelace": SimpleNamespace(resources=yaml_col)},
            http=_FakeHttp(),
            async_add_executor_job=_exec,
        )
        asyncio.run(init_mod._async_register_frontend_card(hass_yaml))
        self.assertTrue(hass_yaml.data.get(init_mod._CARD_REGISTERED_KEY))

        # 4) Explicit empty schema on refresh + parse_text 50k cap + async_add_note 12k cap
        registered: dict[tuple[str, str], dict] = {}

        class _SvcReg:
            def has_service(self, d, s):
                return (d, s) in registered

            def async_register(self, d, s, handler, schema=None, supports_response=None, admin_only=False):
                registered[(d, s)] = {"handler": handler, "schema": schema, "admin_only": admin_only}

        svc_hass = SimpleNamespace(
            data={},
            services=_SvcReg(),
            states=SimpleNamespace(get=lambda _e: None, async_all=lambda _d=None: []),
        )
        note_client = SimpleNamespace(async_parse_text=AsyncMock(return_value={"ok": True, "actions": []}))
        note_coord = coord_mod.AulaSmartCoordinator(svc_hass, entry, note_client)
        note_coord.async_force_refresh = AsyncMock()
        svc_hass.data[const_mod.DOMAIN] = {entry.entry_id: note_coord}
        init_mod._register_services(svc_hass)
        self.assertIsNotNone(registered[(const_mod.DOMAIN, "refresh")]["schema"])

        parse_handler = registered[(const_mod.DOMAIN, "parse_text")]["handler"]
        from homeassistant.core import ServiceCall
        with self.assertRaises(HomeAssistantError):
            asyncio.run(
                parse_handler(
                    ServiceCall(const_mod.DOMAIN, "parse_text", {"text": "X" * (const_mod.MAX_PARSE_TEXT_CHARS + 1)})
                )
            )
        asyncio.run(note_coord.async_add_note(note_id="n_big", text="A" * (const_mod.MAX_NOTE_TEXT_CHARS + 500)))
        self.assertEqual(len(note_coord._notes[-1]["text"]), const_mod.MAX_NOTE_TEXT_CHARS)

        # 5) Reconfigure clears stale CONF_CHILDREN in options and switches title Engine-only <-> Full
        discovered = [
            {
                "name": "Freja",
                "sensor_entity_id": "sensor.skole_freja",
                "calendar_entity_id": "calendar.skoleskema_freja",
                "institution_type": "school",
            }
        ]
        reconf_entry = ConfigEntry(
            entry_id="e_rec_title",
            title="Aula Smart (Local)",
            unique_id="aula_smart_http://aula-local-engine:8787",
            data={
                const_mod.CONF_ENGINE_URL: "http://aula-local-engine:8787",
                const_mod.CONF_CHILDREN: discovered,
            },
            options={
                const_mod.CONF_CHILDREN: discovered,
                const_mod.CONF_SCAN_INTERVAL: 30,
            },
        )
        reconf_flow = cf_mod.AulaSmartConfigFlow()
        reconf_flow.hass = SimpleNamespace(
            states=SimpleNamespace(async_all=lambda _d=None: [], get=lambda _e: None),
            data={},
        )
        reconf_flow._reconfigure_entry = reconf_entry
        reconf_flow._current_entries = [reconf_entry]
        health_ok = engine_mod.EngineHealth(
            ok=True, engine="aula-local-engine", version="0.1.0", parser_version="0.3.3",
            ocr_enabled=True, ocr_available=True, onnx_enabled=False, onnx_available=False,
            onnx_ready=False, onnx_model_id=None,
        )
        with (
            patch.object(cf_mod, "discover_aula_children", return_value=discovered),
            patch.object(cf_mod.AulaLocalEngineClient, "async_health", AsyncMock(return_value=health_ok)),
        ):
            r_engine_only = asyncio.run(
                reconf_flow.async_step_reconfigure(
                    {const_mod.CONF_ENGINE_URL: "http://aula-local-engine:8787", "selected_sensors": []}
                )
            )
            self.assertEqual(r_engine_only["reason"], "reconfigure_successful")
            self.assertEqual(reconf_entry.title, "Aula Smart (Local Engine)")
            self.assertEqual(reconf_entry.data[const_mod.CONF_CHILDREN], [])
            self.assertNotIn(const_mod.CONF_CHILDREN, reconf_entry.options)
            self.assertEqual(reconf_entry.options[const_mod.CONF_SCAN_INTERVAL], 30)

            r_full = asyncio.run(
                reconf_flow.async_step_reconfigure(
                    {const_mod.CONF_ENGINE_URL: "http://aula-local-engine:8787", "selected_sensors": ["sensor.skole_freja"]}
                )
            )
            self.assertEqual(r_full["reason"], "reconfigure_successful")
            self.assertEqual(reconf_entry.title, "Aula Smart (Local)")
            self.assertEqual(len(reconf_entry.data[const_mod.CONF_CHILDREN]), 1)

        # 6) WS base64 executor offload, size check before encode, engine_url redaction, save_draft [dict] schema
        executor_calls: list[Any] = []

        async def _tracking_exec(fn, *args):
            executor_calls.append(fn)
            return fn(*args)

        class _WSConn:
            def __init__(self):
                self.results = {}
                self.errors = {}

            def send_result(self, mid, payload=None):
                self.results[mid] = payload

            def send_error(self, mid, code, message):
                self.errors[mid] = (code, message)

        ws_conn = _WSConn()
        ws_client = SimpleNamespace(
            async_parse_document=AsyncMock(
                side_effect=engine_mod.EngineConnectionError(
                    "Failed calling http://internal-secret-host:8787/v1/parse-document: connection refused"
                )
            )
        )
        ws_hass = SimpleNamespace(
            states=SimpleNamespace(get=lambda _e: None, async_all=lambda _d=None: []),
            data={},
            async_add_executor_job=_tracking_exec,
        )
        ws_coord = coord_mod.AulaSmartCoordinator(ws_hass, entry, ws_client)
        ws_hass.data[const_mod.DOMAIN] = {entry.entry_id: ws_coord}

        # Oversized upload must fail BEFORE calling executor
        ws_view = upload_mod.AulaSmartParseUploadView(ws_hass)
        st_big, body_big = asyncio.run(
            _post_multipart(
                ws_view,
                fields={"filename": "big.pdf", "mime_type": "application/pdf"},
                file_bytes=b"A" * (const_mod.MAX_MEDIA_FILE_BYTES + 128),
                filename="big.pdf",
                file_mime="application/pdf",
            )
        )
        self.assertEqual((st_big, body_big["code"]), (413, "payload_too_large"))
        self.assertEqual(len(executor_calls), 0)

        # Valid upload offloads base64+MIME prep to executor and redacts engine_url from error message
        st_ok_err, body_ok_err = asyncio.run(
            _post_multipart(
                ws_view,
                fields={"filename": "slip.pdf", "mime_type": "application/pdf"},
                file_bytes=b"sample",
                filename="slip.pdf",
                file_mime="application/pdf",
            )
        )
        self.assertEqual(len(executor_calls), 1)
        self.assertEqual((st_ok_err, body_ok_err["code"]), (502, "engine_error"))
        self.assertNotIn("internal-secret-host", body_ok_err["error"])
        self.assertIn("connection_error", body_ok_err["error"])

        # ws_get_rich_data redacts raw internal exception details
        with patch.object(ws_mod, "async_collect_rich_data", AsyncMock(side_effect=RuntimeError("secret://internal"))):
            asyncio.run(ws_mod.ws_get_rich_data(ws_hass, ws_conn, {"id": 103, "type": "aula_smart/get_rich_data"}))
        self.assertEqual(ws_conn.errors[103][0], "rich_data_error")
        self.assertNotIn("secret://internal", ws_conn.errors[103][1])

        # ws_save_draft schema enforces list of dicts
        save_schema = getattr(ws_mod.ws_save_draft, "_ws_schema", {})
        items_validator = next(
            v for k, v in save_schema.items() if str(getattr(k, "schema", k)) == "items"
        )
        self.assertEqual(items_validator, [dict])

        # Translations: no unused no_children_selected key
        for tf in (
            COMP_DIR / "strings.json",
            COMP_DIR / "translations" / "en.json",
            COMP_DIR / "translations" / "da.json",
        ):
            parsed = json.loads(tf.read_text("utf-8"))
            self.assertNotIn("no_children_selected", parsed["config"]["error"])
            self.assertIn("ai_task", parsed["config"]["step"]["reconfigure"]["data_description"]["selected_sensors"])

    def test_p0_privacy_hygiene_and_backend_hardening(self) -> None:
        """Verify P0 fixes: log redaction, sanitized errors, unrecorded attrs, picked_up_by, ai_task JSON/weekplan, WS base64."""
        import base64
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from homeassistant.components import ai_task as ha_ai_task, conversation as ha_conv
        from homeassistant.config_entries import ConfigEntry
        from homeassistant.exceptions import HomeAssistantError
        from homeassistant.helpers.update_coordinator import UpdateFailed

        ai_mod = _load_submodule("ai_task")
        bs_mod = _load_submodule("binary_sensor")
        const_mod = _load_submodule("const")
        coord_mod = _load_submodule("coordinator")
        engine_mod = _load_submodule("engine_client")
        init_mod = _load_submodule("__init__")
        sensor_mod = _load_submodule("sensor")
        sh_mod = _load_submodule("sensor_helpers")
        ws_mod = _load_submodule("websocket_api")
        upload_mod = _load_submodule("upload_view")

        # 1) Dead constants removed from const.py
        self.assertFalse(hasattr(const_mod, "CONF_ENABLE_ATTACHMENTS"))
        self.assertFalse(hasattr(const_mod, "INSTITUTION_TYPES"))

        # 2) _unrecorded_attributes expanded on sensors & added on binary_sensors
        sensor_unrec = sensor_mod._BaseAulaSensor._unrecorded_attributes
        for key in (
            "active_summary", "summary", "next_task", "lessons_summary",
            "child", "presence_state", "location", "check_in", "check_out",
            "picked_up_short", "sleep_today", "engine_url",
        ):
            self.assertIn(key, sensor_unrec)
        for bs_cls in (
            bs_mod.AulaSchoolBagReadyBinarySensor,
            bs_mod.AulaChildSchoolBagReadyBinarySensor,
        ):
            bs_unrec = getattr(bs_cls, "_unrecorded_attributes", frozenset())
            self.assertIn("summary", bs_unrec)
            self.assertIn("child", bs_unrec)

        # 3) merge_children_status strips raw picked_up_by while preserving picked_up_short
        merged = sh_mod.merge_children_status(
            [{"name": "Emil", "picked_up_by": "Anders Jensen (Far)", "presence_state": "Hentet"}],
            [{"name": "Emil", "showTomorrow": True, "flipReason": "checked_out"}],
        )
        self.assertNotIn("picked_up_by", merged[0])
        self.assertEqual(merged[0]["picked_up_short"], "Far")

        # 4) coordinator.py logs count (not child name) on empty_ugeplan_glitch & sanitizes EngineConnectionError
        secret_child = "HemmeligtBarnNavn"
        secret_url = "http://secret-internal-engine:8787/v1/reconcile"

        class _FailingClient:
            base_url = "http://secret-internal-engine:8787"

            async def async_health(self):
                raise engine_mod.EngineConnectionError(f"Failed calling {secret_url}: connection refused")

            async def async_reconcile(self, _payload):
                raise AssertionError("should not reach reconcile")

            async def async_parse_text(self, _payload):
                raise engine_mod.EngineConnectionError(f"Failed calling {secret_url}: connection refused")

        class _FakeState:
            def __init__(self, state: str, attrs: dict):
                self.state = state
                self.attributes = attrs

        hass = SimpleNamespace(
            data={},
            states=SimpleNamespace(
                get=lambda eid: _FakeState("Til stede", {"ugeplan": ""}) if eid == "sensor.aula_child" else None,
                async_all=lambda _d=None: [],
            ),
            services=SimpleNamespace(has_service=lambda _d, _s: False),
        )
        entry = ConfigEntry(
            entry_id="e_p0",
            data={
                const_mod.CONF_ENGINE_URL: "http://secret-internal-engine:8787",
                const_mod.CONF_CHILDREN: [
                    {"name": secret_child, "sensor_entity_id": "sensor.aula_child", "institution_type": "school"}
                ],
            },
        )
        coord = coord_mod.AulaSmartCoordinator(hass, entry, _FailingClient())
        coord._last_good = {"ok": True, "today": "2026-12-14", "actions": [{"id": "a1"}], "husk": [{"id": "a1"}]}
        coord._had_week_plans = {secret_child.lower(): True}
        with self.assertLogs(coord_mod._LOGGER, level="WARNING") as cm:
            asyncio.run(coord._async_update_data())
        joined_logs = "\n".join(cm.output)
        self.assertNotIn(secret_child, joined_logs)
        self.assertNotIn(secret_child.lower(), joined_logs)
        self.assertIn("1 child(ren)", joined_logs)

        # Force refresh -> engine error must sanitize last_error and warning log
        coord._force_next = True
        with self.assertLogs(coord_mod._LOGGER, level="WARNING") as cm_err:
            res_deg = asyncio.run(coord._async_update_data())
        self.assertEqual(res_deg["last_error"], "connection_error")
        self.assertNotIn("secret-internal-engine", "\n".join(cm_err.output))

        # Without _last_good -> UpdateFailed must also be sanitized
        coord._last_good = None
        coord._force_next = True
        with self.assertRaises(UpdateFailed) as uf_ctx:
            asyncio.run(coord._async_update_data())
        self.assertEqual(str(uf_ctx.exception), "connection_error")
        self.assertNotIn("secret-internal-engine", str(uf_ctx.exception))

        # 5) ai_task.py: arbitrary *_json does NOT receive events; generic "ugeplan" mention does NOT trigger weekplan
        class _FakeReq:
            def __init__(self, key):
                self.schema = key

        _FakeReq.__name__ = "Required"
        json_struct = SimpleNamespace(
            schema={
                _FakeReq("events_json"): str,
                _FakeReq("husk_json"): str,
                _FakeReq("custom_meta_json"): str,
            }
        )
        shaped = ai_mod.shape_structured_response(
            json_struct,
            actions=[{"id": "x1", "title": "Skovtur", "date": "2026-12-15", "type": "tur"}],
            husk=[{"id": "x1", "title": "Skovtur", "date": "2026-12-15", "type": "tur"}],
            parent_tasks=[],
            today_iso="2026-12-14",
        )
        self.assertEqual(len(json.loads(shaped["events_json"])), 1)
        self.assertEqual(len(json.loads(shaped["husk_json"])), 1)
        self.assertEqual(shaped["custom_meta_json"], "")

        reconcile_called = False
        parse_text_calls: list[dict] = []

        class _RouteClient:
            async def async_reconcile(self, _p):
                nonlocal reconcile_called
                reconcile_called = True
                return {"ok": True, "actions": [], "husk": [], "parentTasks": []}

            async def async_parse_text(self, payload):
                parse_text_calls.append(payload)
                return {"ok": True, "actions": [], "husk": [], "parentTasks": []}

        ai_coord = SimpleNamespace(client=_RouteClient(), _opt=lambda _k, d=None: d)
        ai_ent = ai_mod.AulaLocalAITaskEntity(ai_coord, entry)
        asyncio.run(
            ai_ent._async_generate_data(
                ha_ai_task.GenDataTask(
                    instructions=(
                        "Du analyserer beskeder, opslag og ugeplaner fra Aula.\n"
                        "Emne: <<<AULA Skovtur AULA>>>\n"
                        "Tekst: <<<AULA Husk gummistøvler i morgen AULA>>>"
                    )
                ),
                ha_conv.ChatLog(conversation_id="c-no-weekplan"),
            )
        )
        self.assertFalse(reconcile_called)
        self.assertEqual(len(parse_text_calls), 1)
        self.assertEqual(parse_text_calls[0]["source"], "post")

        # ai_task EngineConnectionError must be sanitized
        ai_fail_coord = SimpleNamespace(client=_FailingClient(), _opt=lambda _k, d=None: d)
        ai_fail_ent = ai_mod.AulaLocalAITaskEntity(ai_fail_coord, entry)
        with self.assertRaises(HomeAssistantError) as ai_err_ctx:
            asyncio.run(
                ai_fail_ent._async_generate_data(
                    ha_ai_task.GenDataTask(instructions='"""Husk madpakke"""'),
                    ha_conv.ChatLog(conversation_id="c-err"),
                )
            )
        self.assertNotIn("secret-internal-engine", str(ai_err_ctx.exception))
        self.assertIn("connection_error", str(ai_err_ctx.exception))

        # 6) HTTP upload view encodes bytes off-loop to content_base64 and redacts warning log
        doc_kwargs: list[dict] = []

        class _WSClient:
            async def async_parse_document(self, **kwargs):
                doc_kwargs.append(kwargs)
                raise engine_mod.EngineConnectionError(f"Failed calling {secret_url}: timeout")

        ws_hass = SimpleNamespace(
            states=SimpleNamespace(get=lambda _e: None, async_all=lambda _d=None: []),
            data={},
            async_add_executor_job=lambda fn, *args: asyncio.sleep(0, result=fn(*args)),
        )
        ws_coord = coord_mod.AulaSmartCoordinator(ws_hass, entry, _WSClient())
        ws_hass.data[const_mod.DOMAIN] = {entry.entry_id: ws_coord}
        ws_view = upload_mod.AulaSmartParseUploadView(ws_hass)
        raw_bytes = b"pdf-sample"
        raw_b64 = base64.b64encode(raw_bytes).decode("ascii")
        with self.assertLogs(upload_mod._LOGGER, level="WARNING") as ws_logs:
            st_901, body_901 = asyncio.run(
                _post_multipart(
                    ws_view,
                    fields={"filename": "seddel.pdf", "mime_type": "application/pdf"},
                    file_bytes=raw_bytes,
                    filename="seddel.pdf",
                    file_mime="application/pdf",
                )
            )
        self.assertEqual(len(doc_kwargs), 1)
        self.assertEqual(doc_kwargs[0].get("content_base64"), raw_b64)
        self.assertNotIn("content_bytes", doc_kwargs[0])
        self.assertNotIn("secret-internal-engine", "\n".join(ws_logs.output))
        self.assertEqual(st_901, 502)
        self.assertIn("timeout", body_901["error"])

    def test_hardening_probatio_selectors_and_shape(self) -> None:
        from types import SimpleNamespace

        ai_mod = _load_submodule("ai_task")

        class _FakeKey:
            def __init__(self, key: str):
                self.schema = key

        class _FakeRequired(_FakeKey):
            pass

        _FakeRequired.__name__ = "Required"

        class _FakeSelector:
            def __init__(self, selector_type: str, config: dict | None = None):
                self.selector_type = selector_type
                self.config = config or {}

        class _FakeAll:
            def __init__(self, *validators):
                self.validators = list(validators)

        structure = SimpleNamespace(
            schema={
                _FakeRequired("relevant"): _FakeSelector("boolean"),
                _FakeRequired("haster"): _FakeSelector("boolean"),
                _FakeRequired("antal"): _FakeSelector("number"),
                _FakeKey("events"): _FakeSelector("object", {"multiple": False}),
                _FakeKey("actions"): _FakeSelector("object", {"multiple": True}),
                _FakeKey("husk"): _FakeSelector("select", {"options": [], "multiple": True}),
                _FakeRequired("extra_bool"): _FakeAll(object(), _FakeSelector("boolean")),
                _FakeRequired("extra_num"): _FakeSelector("number"),
                _FakeRequired("extra_txt"): _FakeSelector("text"),
            }
        )
        shaped_empty = ai_mod.shape_structured_response(
            structure,
            actions=[],
            husk=[],
            parent_tasks=[],
            today_iso="2026-12-19",
        )
        self.assertIs(shaped_empty["relevant"], False)
        self.assertIs(shaped_empty["haster"], False)
        self.assertEqual(shaped_empty["antal"], 0)
        self.assertEqual(shaped_empty["events"], [])
        self.assertEqual(shaped_empty["actions"], [])
        self.assertEqual(shaped_empty["husk"], [])
        self.assertIs(shaped_empty["extra_bool"], False)
        self.assertEqual(shaped_empty["extra_num"], 0)
        self.assertEqual(shaped_empty["extra_txt"], "")

    def test_hardening_coordinator_force_race_hash_and_cause(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import patch
        from homeassistant.config_entries import ConfigEntry
        from homeassistant.helpers.update_coordinator import UpdateFailed

        coord_mod = _load_submodule("coordinator")
        engine_mod = _load_submodule("engine_client")
        const_mod = _load_submodule("const")

        class _FakeState:
            def __init__(self, state: str, attrs: dict):
                self.state = state
                self.attributes = attrs

        health = engine_mod.EngineHealth(
            ok=True, engine="aula-local-engine", version="0.1.0", parser_version="1.0.0",
            ocr_enabled=True, ocr_available=True, onnx_enabled=False, onnx_available=False,
            onnx_ready=False, onnx_model_id=None,
        )

        class _FlakyClient:
            def __init__(self):
                self.fail = False
                self.calls = 0

            async def async_health(self):
                self.calls += 1
                if self.fail:
                    raise engine_mod.EngineConnectionError("HTTP 500 from http://secret-host:8787/v1/reconcile: BODY_LEAK")
                return health

            async def async_reconcile(self, _payload):
                return {"ok": True, "today": "2026-12-19", "actions": [{"id": "a1", "title": "Madpakke"}], "husk": [{"id": "a1", "title": "Madpakke"}]}

        class _NoopStore:
            def __init__(self, *_a):
                pass
            async def async_save(self, _data):
                return None

        hass = SimpleNamespace(
            data={},
            states=SimpleNamespace(
                get=lambda eid: _FakeState("Til stede", {"ugeplan": "Uge 51"}) if eid == "sensor.aula_freja" else None,
                async_all=lambda _d=None: [],
            ),
        )
        entry = ConfigEntry(
            entry_id="e_hard",
            data={const_mod.CONF_CHILDREN: [{"name": "Freja", "sensor_entity_id": "sensor.aula_freja", "institution_type": "school"}]},
        )
        client = _FlakyClient()
        with patch.object(coord_mod, "Store", _NoopStore):
            coord = coord_mod.AulaSmartCoordinator(hass, entry, client)

        # 1) Initial poll succeeds and caches input hash
        res1 = asyncio.run(coord._async_update_data())
        coord.data = res1
        self.assertFalse(res1["engine_degraded"])
        self.assertIsNotNone(coord._last_input_hash)
        self.assertEqual(client.calls, 1)

        # 2) Forced poll fails -> must clear _last_input_hash and stay degraded on next unchanged poll
        client.fail = True
        coord._force_next = True
        res2 = asyncio.run(coord._async_update_data())
        coord.data = res2
        self.assertTrue(res2["engine_degraded"])
        self.assertEqual(res2["last_error"], "http_500")
        self.assertIsNone(coord._last_input_hash)

        res3 = asyncio.run(coord._async_update_data())
        self.assertTrue(res3["engine_degraded"])
        self.assertEqual(res3["last_error"], "http_500")
        self.assertEqual(client.calls, 3)

        # 3) First-refresh failure strips __cause__ (no URL/body leak)
        coord._last_good = None
        coord.data = None
        coord._force_next = True
        with self.assertRaises(UpdateFailed) as uf_ctx:
            asyncio.run(coord._async_update_data())
        self.assertEqual(str(uf_ctx.exception), "http_500")
        self.assertIsNone(uf_ctx.exception.__cause__)

        # 4) In-flight Poll 1 must not clear a forced refresh queued concurrently
        client.fail = False
        coord._last_good = None
        coord._last_input_hash = None
        coord._force_seq = 0
        coord._handled_force_seq = 0
        reconcile_calls = 0

        async def _run_race():
            nonlocal reconcile_calls
            orig_collect = coord_mod.async_collect_reconcile_and_snapshot
            gate = asyncio.Event()
            entered = asyncio.Event()

            async def _slow_collect(*args, **kwargs):
                if reconcile_calls == 0:
                    entered.set()
                    await gate.wait()
                return await orig_collect(*args, **kwargs)

            orig_rec = client.async_reconcile

            async def _count_rec(payload):
                nonlocal reconcile_calls
                reconcile_calls += 1
                return await orig_rec(payload)

            client.async_reconcile = _count_rec
            with patch.object(coord_mod, "async_collect_reconcile_and_snapshot", _slow_collect):
                t1 = asyncio.create_task(coord._async_update_data())
                await entered.wait()
                coord._force_seq += 1  # queued async_force_refresh while Poll 1 is in flight
                gate.set()
                coord.data = await t1
                self.assertTrue(coord._force_next)
                await coord._async_update_data()

        asyncio.run(_run_race())
        self.assertEqual(reconcile_calls, 2)
        self.assertFalse(coord._force_next)

    def test_hardening_uri_ssrf_redirects_ws_throttle_and_remove_entry(self) -> None:
        import base64
        from types import SimpleNamespace
        from unittest.mock import patch
        from homeassistant.config_entries import ConfigEntry
        from homeassistant.exceptions import HomeAssistantError

        const_mod = _load_submodule("const")
        coord_mod = _load_submodule("coordinator")
        slug_mod = _load_submodule("slug_helpers")
        sensor_h = _load_submodule("sensor_helpers")
        storage_h = _load_submodule("storage_helpers")
        ws_mod = _load_submodule("websocket_api")
        upload_mod = _load_submodule("upload_view")
        init_mod = _load_submodule("__init__")
        engine_mod = _load_submodule("engine_client")

        # 1) URI scheme allowlist across draft/WS helpers; compact_item omits phone fields completely
        for bad in ("javascript:alert(1)", "data:text/html,<script>", "vbscript:msgbox(1)", "tel:+4520304050"):
            self.assertIsNone(slug_mod.sanitize_sms_href(bad))
            compact = sensor_h.compact_item({"id": "1", "title": "x", "rsvpPhone": "+4520304050", "smsRsvpHref": bad}, {})
            self.assertNotIn("rsvp_phone", compact)
            self.assertNotIn("sms_rsvp_href", compact)
            self.assertIsNone(storage_h.normalize_confirmed_draft_items([{"title": "x", "smsRsvpHref": bad}], today_iso="2026-12-19")[0]["smsRsvpHref"])
            self.assertIsNone(ws_mod._draft_action_view({"id": "1", "title": "x", "smsRsvpHref": bad})["sms_rsvp_href"])
        good_sms = "sms:+4520304050?body=Ja"
        self.assertEqual(slug_mod.sanitize_sms_href(good_sms), good_sms)
        compact_good = sensor_h.compact_item({"id": "1", "title": "x", "rsvpPhone": "+4520304050", "smsRsvpHref": good_sms}, {})
        self.assertNotIn("rsvp_phone", compact_good)
        self.assertNotIn("sms_rsvp_href", compact_good)

        # 2) Link-local / unspecified / multicast blocked, loopback & hostnames allowed
        for bad_url in (
            "http://169.254.169.254/latest/meta-data",
            "http://[fe80::1]:8787",
            "http://[::ffff:169.254.169.254]:8787",
            "http://0.0.0.0:8787",
        ):
            self.assertIsNone(slug_mod.validate_engine_url(bad_url), bad_url)
        for ok_url in ("http://127.0.0.1:8787", "http://[::1]:8787", "http://aula-local-engine:8787"):
            self.assertEqual(slug_mod.validate_engine_url(ok_url), ok_url)

        # 3) engine_client passes allow_redirects=False and blocks 307/308
        captured_kwargs = {}

        class _FakeResp:
            status = 307
            async def text(self): return "redirect"
            async def json(self, content_type=None): return {}
            async def __aenter__(self): return self
            async def __aexit__(self, *_a): return False

        class _FakeSession:
            def request(self, _method, _url, **kwargs):
                captured_kwargs.update(kwargs)
                return _FakeResp()

        client = engine_mod.AulaLocalEngineClient(_FakeSession(), "http://aula-local-engine:8787")
        with self.assertRaises(engine_mod.EngineConnectionError) as redir_ctx:
            asyncio.run(client.async_reconcile({"ok": True}))
        self.assertIs(captured_kwargs.get("allow_redirects"), False)
        self.assertIn("HTTP 307", str(redir_ctx.exception))

        # 4) HTTP upload view enforces concurrency lock & cooldown + clear_upload_throttle resets
        class _SlowParseClient:
            def __init__(self):
                self.started = asyncio.Event()
                self.release = asyncio.Event()
                self.calls = 0

            async def async_parse_document(self, **_kw):
                self.calls += 1
                self.started.set()
                await self.release.wait()
                return {"ok": True, "extraction": {}, "actions": []}

        async def _run_exec(fn, *args):
            return fn(*args)

        hass = SimpleNamespace(data={}, async_add_executor_job=_run_exec)
        entry = ConfigEntry(entry_id="e_ws_thr", data={})
        slow_client = _SlowParseClient()
        coord = coord_mod.AulaSmartCoordinator(hass, entry, slow_client)
        hass.data = {const_mod.DOMAIN: {entry.entry_id: coord}}
        view = upload_mod.AulaSmartParseUploadView(hass)

        async def _run_throttle():
            app = aiohttp_web.Application(client_max_size=16 * 1024 * 1024)
            app.router.add_post(view.url, view.post)
            runner = aiohttp_web.AppRunner(app)
            await runner.setup()
            site = aiohttp_web.TCPSite(runner, "127.0.0.1", 0)
            await site.start()
            try:
                port = site._server.sockets[0].getsockname()[1]
                url = f"http://127.0.0.1:{port}{view.url}"

                async def _send():
                    form = aiohttp.FormData()
                    form.add_field("file", b"ok", filename="a.pdf", content_type="application/pdf")
                    async with aiohttp.ClientSession() as session:
                        async with session.post(url, data=form) as resp:
                            return resp.status, await resp.json()

                t1 = asyncio.create_task(_send())
                await slow_client.started.wait()
                r2 = await _send()
                slow_client.release.set()
                r1 = await t1
                # Immediately after completion -> cooldown rejects rapid retry
                r3 = await _send()
                upload_mod.clear_upload_throttle(hass, entry.entry_id)
                return r1, r2, r3
            finally:
                await runner.cleanup()

        (st1, b1), (st2, b2), (st3, b3) = asyncio.run(_run_throttle())
        self.assertEqual((st2, b2["code"]), (429, "upload_in_progress"))
        self.assertEqual((st3, b3["code"]), (429, "rate_limited"))
        self.assertEqual(st1, 200)
        self.assertTrue(b1["ok"])
        self.assertEqual(slow_client.calls, 1)

        # 5) async_remove_entry removes persisted Store
        removed = []

        class _FakeStore:
            def __init__(self, _hass, _ver, key):
                self.key = key

            async def async_remove(self):
                removed.append(self.key)

        with patch.object(init_mod, "Store", _FakeStore):
            asyncio.run(init_mod.async_remove_entry(hass, entry))
        self.assertEqual(removed, [f"{const_mod.DOMAIN}.{entry.entry_id}"])

        # 6) parse_text / parse_media sanitize __cause__ (from None)
        async def _raise_eng(*_a, **_kw):
            raise engine_mod.EngineConnectionError("HTTP 500 from http://secret-host:8787/x: LEAK")

        svc_hass = SimpleNamespace(
            data={const_mod.DOMAIN: {entry.entry_id: coord}},
            async_add_executor_job=_run_exec,
            services=SimpleNamespace(
                registered={},
                has_service=lambda d, s: (d, s) in svc_hass.services.registered,
                async_register=lambda d, s, h, **kw: svc_hass.services.registered.__setitem__((d, s), h),
            ),
        )
        coord.client = SimpleNamespace(async_parse_text=_raise_eng, async_parse_document=_raise_eng)
        init_mod._register_services(svc_hass)
        with self.assertRaises(HomeAssistantError) as pt_ctx:
            asyncio.run(svc_hass.services.registered[(const_mod.DOMAIN, "parse_text")](SimpleNamespace(data={"text": "hej"})))
        self.assertIsNone(pt_ctx.exception.__cause__)

        with patch.object(init_mod, "_read_allowed_media_file", return_value=("a.pdf", "a", "application/pdf", b"pdf")):
            with self.assertRaises(HomeAssistantError) as pm_ctx:
                asyncio.run(svc_hass.services.registered[(const_mod.DOMAIN, "parse_media")](SimpleNamespace(data={"file_path": "/media/a.pdf"})))
        self.assertIsNone(pm_ctx.exception.__cause__)

    def test_privacy_redteam_ssrf_sms_engine_chain_and_diagnostics(self) -> None:
        """Regression tests for Harness2 privacy-pii-redteam findings (100% synthetic)."""
        from types import SimpleNamespace
        import aiohttp
        from homeassistant.config_entries import ConfigEntry

        slug_mod = _load_submodule("slug_helpers")
        engine_mod = _load_submodule("engine_client")
        diag_mod = _load_submodule("diagnostics")

        # 1) validate_engine_url blocks C0/DEL control chars, trailing dots, and non-canonical IPv4/IPv6
        for bad_url in (
            "http://aula-local-engine:8787/\x00evil",
            "http://aula-local-engine:8787/\x1b[31m",
            "http://aula-local-engine:8787/\x7f",
            "http://aula-local-engine:8787/\x0b",
            "http://169.254.169.254./latest/meta-data",
            "http://127.0.0.1.:8787",
            "http://aula-local-engine.:8787",
            "http://.aula-local-engine:8787",
            "http://a..b:8787",
            "http://0177.0.0.1:8787",
            "http://0251.0376.0251.0376/latest/meta-data",
            "http://0x7f.0.0.1:8787",
            "http://0xa9.0xfe.0xa9.0xfe/latest/meta-data",
            "http://2130706433:8787",
            "http://2852039166/latest/meta-data",
            "http://127.1:8787",
            "http://127.0.1:8787",
            "http://0/latest/meta-data",
            "http://0.0.0.1:8787",
            "http://08.0.0.1:8787",
            "http://[2002:a9fe:a9fe::]:8787",
            "http://[::ffff:0.0.0.0]:8787",
            "http://[::ffff:0177.0.0.1]:8787",
        ):
            self.assertIsNone(slug_mod.validate_engine_url(bad_url), bad_url)

        for ok_url in (
            "http://127.0.0.1:8787",
            "http://10.0.0.5:8787",
            "http://[::1]:8787",
            "http://[::ffff:127.0.0.1]:8787",
            "http://aula-local-engine:8787",
            "http://77e7bd71-aula-local-engine:8787",
            "https://engine.example.invalid:8787/sub",
        ):
            self.assertEqual(slug_mod.validate_engine_url(ok_url), ok_url, ok_url)
        self.assertEqual(
            slug_mod.validate_engine_url("  http://127.0.0.1:8787/  "),
            "http://127.0.0.1:8787",
        )

        # 2) sanitize_sms_href rejects raw/encoded control chars and extra query parameters
        for bad_sms in (
            "sms:+4520304050?body=Ja\x00Evil",
            "sms:+4520304050?body=Ja\x07Evil",
            "sms:+4520304050?body=Ja\x1bEvil",
            "sms:+4520304050?body=Ja\x7fEvil",
            "sms:+4520304050\x0b",
            "sms:+4520304050?body=Ja%0d%0aEvil",
            "sms:+4520304050?body=Ja%00Evil",
            "sms:+4520304050?body=Ja&foo=bar",
            "sms:+4520304050?body=Ja&amp;foo=bar",
        ):
            self.assertIsNone(slug_mod.sanitize_sms_href(bad_sms), repr(bad_sms))
        for ok_sms in (
            "sms:12345678",
            "sms:+4520304050?body=Ja%20tak",
            "sms:+4520304050?body=Kommer",
        ):
            self.assertEqual(slug_mod.sanitize_sms_href(ok_sms), ok_sms, ok_sms)

        # 3) engine_client severs __cause__ (from None) and redacts URL/query/body
        class _ErrSession:
            def request(self, _method, url, **_kwargs):
                raise aiohttp.ClientError(f"boom calling {url}")

        class _BadStatusResp:
            def __init__(self, status, body):
                self.status = status
                self._body = body

            async def text(self):
                return self._body

            async def json(self, content_type=None):
                return {"ok": False, "error": "secret_body_tok"}

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_a):
                return False

        class _TimeoutSession:
            def request(self, _method, url, **_kwargs):
                raise TimeoutError(f"timed out calling {url}")

        err_client = engine_mod.AulaLocalEngineClient(
            _ErrSession(), "http://engine.example.invalid:8787?token=aula_secret_xyz"
        )
        with self.assertRaises(engine_mod.EngineConnectionError) as exc_ctx:
            asyncio.run(err_client._request("GET", "/health?api_key=synth_key_999"))
        exc = exc_ctx.exception
        self.assertIsNone(exc.__cause__)
        self.assertTrue(exc.__suppress_context__)
        self.assertNotIn("aula_secret_xyz", str(exc))
        self.assertNotIn("synth_key_999", str(exc))
        self.assertNotIn("engine.example.invalid", str(exc))
        self.assertEqual(diag_mod.sanitize_last_error(exc), "connection_error")

        timeout_client = engine_mod.AulaLocalEngineClient(
            _TimeoutSession(), "http://engine.example.invalid:8787?token=timeout_secret"
        )
        with self.assertRaises(engine_mod.EngineConnectionError) as to_ctx:
            asyncio.run(timeout_client.async_health())
        self.assertIsNone(to_ctx.exception.__cause__)
        self.assertNotIn("timeout_secret", str(to_ctx.exception))
        self.assertEqual(diag_mod.sanitize_last_error(to_ctx.exception), "timeout")

        status_client = engine_mod.AulaLocalEngineClient(
            SimpleNamespace(request=lambda *_a, **_kw: _BadStatusResp(500, "CPR 010190-0001")),
            "http://engine.example.invalid:8787",
        )
        with self.assertRaises(engine_mod.EngineConnectionError) as st_ctx:
            asyncio.run(status_client.async_health())
        self.assertNotIn("010190-0001", str(st_ctx.exception))
        self.assertNotIn("engine.example.invalid", str(st_ctx.exception))
        self.assertEqual(diag_mod.sanitize_last_error(st_ctx.exception), "http_500")

        reconcile_client = engine_mod.AulaLocalEngineClient(
            SimpleNamespace(request=lambda *_a, **_kw: _BadStatusResp(200, "")),
            "http://engine.example.invalid:8787",
        )
        with self.assertRaises(engine_mod.EngineConnectionError) as rec_ctx:
            asyncio.run(reconcile_client.async_reconcile({"ok": True}))
        self.assertNotIn("secret_body_tok", str(rec_ctx.exception))

        # 4) diagnostics allowlists institution_types, parser_version, enabled_gear_rules + case-insensitive TO_REDACT
        entry = ConfigEntry(
            "e_priv",
            data={"children": []},
            options={
                "evening_flip_hour": 16,
                "scan_interval_minutes": 30,
                "enable_posts_messages": False,
                "use_onnx_gate": False,
                "enabled_gear_rules": ["idraet", "regntøj", "skovvej_12", "idraet"],
            },
        )
        coord = SimpleNamespace(
            children_cfg=[
                {"name": "Barn", "sensor_entity_id": "sensor.barn", "institution_type": "Skovvej 12 / 010190-0001"},
                {"name": "Barn2", "sensor_entity_id": "sensor.barn2", "institution_type": "kindergarten"},
                {"name": "Barn3", "sensor_entity_id": "sensor.barn3", "institution_type": "nursery"},
            ],
            completed_ids={},
            data={
                "parserVersion": "0.3.3; secret=sk_test_fake_123 soren@eksempel.invalid",
                "elapsedMs": 15,
                "last_error": "Failed calling http://engine.example.invalid?tok=secret_tok",
                "actions": [],
                "husk": [],
                "parentTasks": [],
                "postSummaries": [],
            },
        )
        diag = asyncio.run(
            diag_mod.async_get_config_entry_diagnostics(
                SimpleNamespace(data={"aula_smart": {"e_priv": coord}}), entry
            )
        )
        self.assertEqual(diag["children_summary"]["institution_types"], ["unknown", "kindergarten", "nursery"])
        self.assertEqual(diag["engine_status"]["parser_version"], "unknown")
        self.assertEqual(diag["options"]["enabled_gear_rules"], ["idraet"])
        self.assertEqual(diag["engine_status"]["last_error"], "connection_error")
        dumped = json.dumps(diag)
        for leak in ("Skovvej 12", "010190-0001", "sk_test_fake_123", "soren@eksempel.invalid", "regntøj", "skovvej_12", "secret_tok"):
            self.assertNotIn(leak, dumped)

        # Valid semver parser_version preserved; overly long string rejected in O(1)
        self.assertEqual(diag_mod._sanitize_parser_version("0.3.3-rc.1"), "0.3.3-rc.1")
        self.assertEqual(diag_mod._sanitize_parser_version("1." + "0" * 6000), "unknown")
        self.assertIsNone(diag_mod._sanitize_parser_version(None))

        # Case-insensitive & tuple/set recursive redaction helper
        red = diag_mod._redact_case_insensitive(
            {
                "accessToken": "tok_synth",
                "API_KEY": "key_synth",
                "nested": ({"Set-Cookie": "sess_synth"}, {"last_error": "connection_error"}),
                "engineUrl": "http://engine.example.invalid",
            }
        )
        red_str = json.dumps(red)
        for leak in ("tok_synth", "key_synth", "sess_synth", "engine.example.invalid"):
            self.assertNotIn(leak, red_str)
        self.assertEqual(red["nested"][1]["last_error"], "connection_error")
        self.assertIsInstance(red["nested"], tuple)
        self.assertGreater(len(diag_mod.TO_REDACT), 20)

    def test_validate_sms_href_and_interval_containment_lesson_consolidation(self) -> None:
        """Verify strict sms: scheme validation across helpers/WS and interval containment overlay suppression."""
        slug_mod = _load_submodule("slug_helpers")
        storage_h = _load_submodule("storage_helpers")
        sensor_h = _load_submodule("sensor_helpers")
        ws_mod = _load_submodule("websocket_api")
        upload_mod = _load_submodule("upload_view")
        collector = _load_submodule("aula_collector")

        for bad_href in (
            "javascript:alert(1)",
            "JAVASCRIPT:alert(1)",
            "data:text/html,<script>alert(1)</script>",
            "vbscript:msgbox(1)",
            "https://example.invalid/rsvp",
            "http://example.invalid/rsvp",
            "sms://12345678",
            "sms:+4512345678?body=<script>",
        ):
            self.assertIsNone(slug_mod.validate_sms_href(bad_href), bad_href)
            draft = storage_h.normalize_confirmed_draft_items(
                [{"title": "Fødselsdag", "sms_rsvp_href": bad_href}],
                today_iso="2026-12-25",
            )[0]
            self.assertIsNone(draft["smsRsvpHref"], bad_href)
            self.assertIsNone(
                ws_mod._draft_action_view({"id": "a1", "title": "Fødselsdag", "sms_rsvp_href": bad_href})[
                    "sms_rsvp_href"
                ],
                bad_href,
            )
            compact_bad = sensor_h.compact_item(
                {"id": "a1", "title": "Fødselsdag", "rsvpPhone": "+4512345678", "sms_rsvp_href": bad_href}, {}
            )
            self.assertNotIn("rsvp_phone", compact_bad)
            self.assertNotIn("sms_rsvp_href", compact_bad)

        valid_sms = "sms:+4512345678?body=Ja%20tak"
        self.assertEqual(slug_mod.validate_sms_href(valid_sms), valid_sms)
        self.assertEqual(
            storage_h.normalize_confirmed_draft_items(
                [{"title": "Fødselsdag", "sms_rsvp_href": valid_sms}],
                today_iso="2026-12-25",
            )[0]["smsRsvpHref"],
            valid_sms,
        )
        self.assertEqual(
            ws_mod._draft_action_view({"id": "a1", "title": "Fødselsdag", "sms_rsvp_href": valid_sms})[
                "sms_rsvp_href"
            ],
            valid_sms,
        )
        compact_valid = sensor_h.compact_item(
            {"id": "a1", "title": "Fødselsdag", "rsvpPhone": "+4512345678", "sms_rsvp_href": valid_sms}, {}
        )
        self.assertNotIn("rsvp_phone", compact_valid)
        self.assertNotIn("sms_rsvp_href", compact_valid)

        # Mid-block co-teacher overlays (PÆD / Støt / TIMA) inside a double lesson or coalesced main blocks
        consolidated = collector._consolidate_day_lessons(
            [
                {"subject": "Dansk", "start": "08:00", "end": "09:30", "note": "Lokale 4"},
                {"subject": "PÆD", "start": "08:45", "end": "09:30", "note": "Lokale 4"},
                {"subject": "Idræt", "start": "09:45", "end": "10:30", "note": "Hal 1"},
                {"subject": "Idræt", "start": "10:30", "end": "11:15", "note": "Hal 1"},
                {"subject": "TIMA", "start": "10:00", "end": "10:45", "note": "Hal 1"},
                {"subject": "Matematik", "start": "11:30", "end": "12:15", "note": None},
                {"subject": "Engelsk", "start": "12:15", "end": "13:00", "note": None},
                {"subject": "Støt", "start": "11:30", "end": "13:00", "note": None},
                {"subject": "Støt", "start": "13:15", "end": "14:00", "note": "Grupperum"},
            ]
        )
        self.assertEqual(
            consolidated,
            [
                {"subject": "Dansk", "start": "08:00", "end": "09:30", "note": "Lokale 4"},
                {"subject": "Idræt", "start": "09:45", "end": "11:15", "note": "Hal 1"},
                {"subject": "Matematik", "start": "11:30", "end": "12:15", "note": None},
                {"subject": "Engelsk", "start": "12:15", "end": "13:00", "note": None},
                {"subject": "Støt", "start": "13:15", "end": "14:00", "note": "Grupperum"},
            ],
        )

    def test_safe_iso_date_and_unified_active_day_window_hardening(self) -> None:
        """Verify safe_iso_date and unified family/child active-day window resolution."""
        from datetime import date as _date

        sh_mod = _load_submodule("sensor_helpers")
        rich_mod = _load_submodule("rich_data")
        sensor_mod = _load_submodule("sensor")
        bs_mod = _load_submodule("binary_sensor")

        self.assertEqual(sh_mod.safe_iso_date("2026-12-26"), _date(2026, 12, 26))
        self.assertEqual(sh_mod.safe_iso_date("2026-12-26T17:15:00+01:00"), _date(2026, 12, 26))
        self.assertEqual(sh_mod.safe_iso_date(" 2026-12-26 08:00:00 "), _date(2026, 12, 26))
        self.assertIs(rich_mod._safe_iso_date, sh_mod.safe_iso_date)

        for bad in ("2026-02-30", "2026-13-45", "2026-12-26junk", "", None, 123):
            self.assertIsNone(sh_mod.safe_iso_date(bad))
            self.assertEqual(sh_mod.safe_iso_date(bad, _date(2026, 12, 1)), _date(2026, 12, 1))

        dt_mod = sys.modules["homeassistant.util.dt"]
        orig_now = dt_mod.now
        dt_mod.now = lambda: datetime(2026, 12, 11, 17, 30, tzinfo=timezone.utc)
        try:
            # Helpers never raise ValueError on malformed or timestamp-suffixed dates
            self.assertEqual(sh_mod.get_active_date_iso("not-a-date", False), "2026-12-11")
            self.assertEqual(sh_mod.get_active_date_iso("2026-12-11T17:30:00+01:00", True), "2026-12-14")
            self.assertFalse(sh_mod.is_weekend_rollover("not-a-date", False))
            self.assertTrue(sh_mod.is_weekend_rollover("2026-12-11T17:30:00+01:00", True))
            self.assertEqual(sh_mod.format_active_day_label("not-a-date", "2026-12-11"), "I dag")
            self.assertEqual(sh_mod.format_active_day_label("2026-12-11", "bad-date"), "bad-date")

            entry = sys.modules["homeassistant.config_entries"].ConfigEntry("e_win")

            class _FakeCoord:
                def __init__(self, data: dict[str, Any]):
                    self.data = data
                    self.completed_ids: dict[str, str] = {}
                    self.dismissed_ids: dict[str, str] = {}
                    self.children_cfg = [{"name": "Emil", "sensor_entity_id": "sensor.aula_emil"}]

            class _FakeStates:
                def async_all(self, _domain=None):
                    return []

                def get(self, _eid):
                    return None

            class _FakeHass:
                states = _FakeStates()

            # 1) Malformed today + malformed activeDay + stale label + non-dict child entry
            malformed_coord = _FakeCoord(
                {
                    "today": "not-a-date",
                    "activeDay": "2026-02-30",
                    "activeDayLabel": "Stale label",
                    "children": ["bad-entry", {"name": "Emil", "showTomorrow": True, "activeDay": "2026-02-30", "activeDayLabel": "Stale child label"}],
                    "children_status": [{"name": "Emil", "show_tomorrow": True}],
                    "husk": [{"id": "h1", "child": "Emil", "date": "2026-12-14", "title": "Husk idrætstøj"}],
                    "actions": [],
                    "postSummaries": [],
                }
            )
            fam = sensor_mod.AulaFamilyHuskSensor(malformed_coord, entry).extra_state_attributes
            nxt = sensor_mod.AulaNextSchoolDaySensor(malformed_coord, entry).extra_state_attributes
            child = sensor_mod.AulaChildHuskSensor(malformed_coord, entry, "Emil").extra_state_attributes
            bs_fam = bs_mod.AulaSchoolBagReadyBinarySensor(malformed_coord, entry).extra_state_attributes
            bs_child = bs_mod.AulaChildSchoolBagReadyBinarySensor(malformed_coord, entry, "Emil").extra_state_attributes
            rich = asyncio.run(rich_mod.async_collect_rich_data(_FakeHass(), malformed_coord))

            for attrs in (fam, nxt, child, bs_fam, bs_child, rich):
                self.assertEqual(attrs["active_day"], "2026-12-14")
                self.assertEqual(attrs["active_day_label"], "Mandag 14/12")
            for attrs in (fam, nxt, child, bs_fam, bs_child):
                self.assertTrue(attrs["is_weekend_rollover"])

            # 2) Timestamp-suffixed today rolls cleanly across all sensors/binary sensors
            ts_coord = _FakeCoord(
                {
                    "today": "2026-12-11T17:15:00+01:00",
                    "children": [{"name": "Emil", "showTomorrow": True}],
                    "children_status": [{"name": "Emil", "show_tomorrow": True}],
                    "husk": [{"id": "h1", "child": "Emil", "date": "2026-12-14", "title": "Husk idrætstøj"}],
                }
            )
            for attrs in (
                sensor_mod.AulaFamilyHuskSensor(ts_coord, entry).extra_state_attributes,
                sensor_mod.AulaChildHuskSensor(ts_coord, entry, "Emil").extra_state_attributes,
                bs_mod.AulaSchoolBagReadyBinarySensor(ts_coord, entry).extra_state_attributes,
                bs_mod.AulaChildSchoolBagReadyBinarySensor(ts_coord, entry, "Emil").extra_state_attributes,
            ):
                self.assertEqual(attrs["active_day"], "2026-12-14")
                self.assertEqual(attrs["active_day_label"], "Mandag 14/12")
                self.assertTrue(attrs["is_weekend_rollover"])

            # 3) Valid engine-provided activeDay + activeDayLabel honored verbatim
            valid_coord = _FakeCoord(
                {
                    "today": "2026-12-11",
                    "activeDay": "2026-12-15",
                    "activeDayLabel": "Tirsdag 15/12",
                    "children": [{"name": "Emil", "showTomorrow": False, "activeDay": "2026-12-16", "activeDayLabel": "Onsdag 16/12"}],
                    "children_status": [{"name": "Emil", "show_tomorrow": False}],
                    "husk": [],
                }
            )
            fam_v = sensor_mod.AulaFamilyHuskSensor(valid_coord, entry).extra_state_attributes
            bs_fam_v = bs_mod.AulaSchoolBagReadyBinarySensor(valid_coord, entry).extra_state_attributes
            child_v = sensor_mod.AulaChildHuskSensor(valid_coord, entry, "Emil").extra_state_attributes
            bs_child_v = bs_mod.AulaChildSchoolBagReadyBinarySensor(valid_coord, entry, "Emil").extra_state_attributes
            self.assertEqual((fam_v["active_day"], fam_v["active_day_label"]), ("2026-12-15", "Tirsdag 15/12"))
            self.assertEqual((bs_fam_v["active_day"], bs_fam_v["active_day_label"]), ("2026-12-15", "Tirsdag 15/12"))
            self.assertEqual((child_v["active_day"], child_v["active_day_label"]), ("2026-12-16", "Onsdag 16/12"))
            self.assertEqual((bs_child_v["active_day"], bs_child_v["active_day_label"]), ("2026-12-16", "Onsdag 16/12"))
        finally:
            dt_mod.now = orig_now

    def test_phone_masking_entity_privacy_and_rich_data_rsvp_contacts(self) -> None:
        from types import SimpleNamespace
        from homeassistant.config_entries import ConfigEntry

        slug_mod = _load_submodule("slug_helpers")
        sensor_mod = _load_submodule("sensor")
        cal_mod = _load_submodule("calendar")
        todo_mod = _load_submodule("todo")
        collector = _load_submodule("aula_collector")
        rich_mod = _load_submodule("rich_data")

        # 1) All common Danish/intl/URI phone formats masked
        for raw in (
            "Svar til 20304050 senest fredag",
            "SMS 20 30 40 50",
            "Ring 20-30-40-50",
            "Tlf: 20.30.40.50",
            "Kontakt 2030 4050",
            "SMS +45 20 30 40 50",
            "Ring 0045 20304050",
            "Skriv til (+45) 20 30 40 50",
            "Svensk kontakt +46 70 123 45 67",
            "Link sms:+4520304050?body=Ja%20tak",
            "Ring tel:20304050",
            "SMS/20304050",
            "tlf./20 30 40 50",
            "SMS 20 30-40 50",
            "Tlf 2030.4050",
            "Ring (20) 30 40 50",
            "Kontakt 2030-4050",
            "Ring 20  30  40  50",
        ):
            masked = slug_mod.mask_phone_numbers(raw)
            self.assertIn(slug_mod.PHONE_MASK, masked, raw)
            self.assertNotIn("20304050", masked.replace(" ", "").replace("-", "").replace(".", "").replace("(", "").replace(")", ""), raw)
            self.assertNotIn("701234567", masked.replace(" ", ""), raw)

        # Explicit known_phone catches non-standard spacing, short numbers, and +45 prefix cleanly
        self.assertNotIn("123456", slug_mod.mask_phone_numbers("Kontakt 12 34 56", known_phone="123456"))
        self.assertEqual(
            slug_mod.mask_phone_numbers("SMS til +45 20 30 40 50", known_phone="+4520304050"),
            f"SMS til {slug_mod.PHONE_MASK}",
        )

        # Masking happens BEFORE truncation at char 200 (no half-leaked phone digits)
        long_quote = ("a" * 196) + "20304050"
        action_trunc = {
            "id": "trunc1",
            "child": "Emil",
            "date": "2026-12-14",
            "title": "Tur",
            "quote": long_quote,
        }
        compact_trunc = _load_submodule("sensor_helpers").compact_item(action_trunc, {})
        self.assertLessEqual(len(compact_trunc["quote"]), 200)
        self.assertNotIn("2030", compact_trunc["quote"])

        # 2) Dates, times, year ranges, MobilePay boxes, amounts, postcodes & URL numeric paths preserved
        for safe_text in (
            "Frist 2026-12-28 kl. 08:00-13:15",
            "Dato 14.12.2026 eller 14/12/2026",
            "Skole 08.00-13.15",
            "Skoleåret 2026-2027",
            "Årsplan 2025-2026",
            "Periode 2020-2025",
            "MobilePay Box 1234AB (554433) · 1.250 kr.",
            "Skolegade 12, 8000 Aarhus",
            "Se https://example.invalid/12345678",
        ):
            self.assertEqual(slug_mod.mask_phone_numbers(safe_text), safe_text, safe_text)

        # 3) Zero raw phone digits across sensors, calendar, todo & child status; WS rich_data preserves RSVP & MP phones
        active_action = {
            "id": "rsvp_1",
            "child": "Emil",
            "date": "2026-12-14",
            "deadline": "2026-12-12",
            "type": "svarfrist",
            "stream": "parent_task",
            "completionKind": "udfoert",
            "title": "Svar til 20304050",
            "timePlace": "Skolegården (tlf 20 30 40 50)",
            "rsvpPhone": "+4520304050",
            "smsRsvpHref": "sms:+4520304050?body=Ja%20tak",
            "mobilePayBox": "1234AB",
            "amountDkk": 50,
            "quote": "Giv besked på SMS 20 30 40 50 senest fredag.",
        }
        mp_phone_action = {
            "id": "mp_phone_1",
            "child": "Emil",
            "date": "2026-12-15",
            "deadline": "2026-12-13",
            "type": "betaling",
            "stream": "parent_task",
            "completionKind": "udfoert",
            "title": "Klassekasse",
            "mobilePayBox": "20304050",
            "amountDkk": 65,
            "quote": "Send 65 kr. via MobilePay 20304050 senest fredag.",
        }
        mp_numeric_box_action = {
            "id": "mp_box_num",
            "child": "Emil",
            "date": "2026-12-15",
            "type": "betaling",
            "stream": "parent_task",
            "completionKind": "udfoert",
            "title": "Turbetaling",
            "mobilePayBox": "54321",
            "amountDkk": 40,
            "quote": "MobilePay Box 54321.",
        }
        dismissed_action = {
            "id": "rsvp_old",
            "child": "Emil",
            "date": "2026-12-15",
            "type": "svarfrist",
            "stream": "parent_task",
            "title": "Skjult opgave 99 88 77 66",
            "timePlace": "Ring/99887766",
            "quote": "Send 99887766",
            "rsvpPhone": "+4599887766",
            "mobilePayBox": "99887766",
            "smsRsvpHref": "sms:+4599887766",
        }
        bad_action = {
            "id": "rsvp_bad",
            "child": "Emil",
            "date": "2026-12-16",
            "type": "svarfrist",
            "stream": "parent_task",
            "title": "Ugyldig link",
            "smsRsvpHref": "javascript:alert(1)",
        }
        entry = ConfigEntry("e_priv")
        coord = SimpleNamespace(
            completed_ids={},
            dismissed_ids={"rsvp_old": "2026-12-10"},
            children_cfg=[],
            _opt=lambda _k, d=None: d,
            data={
                "today": "2026-12-11",
                "activeDay": "2026-12-11",
                "actions": [active_action, mp_phone_action, mp_numeric_box_action, dismissed_action, bad_action],
                "husk": [active_action, mp_phone_action, mp_numeric_box_action],
                "parentTasks": [active_action, mp_phone_action, mp_numeric_box_action],
                "postSummaries": [
                    {
                        "id": "post_1",
                        "title": "Ring på 20 30 40 50",
                        "summary": "Kontakt lærer på +45 20 30 40 50",
                        "reason": "sms:20304050",
                        "relevant": True,
                    }
                ],
            },
        )
        for sensor_cls in (
            sensor_mod.AulaFamilyHuskSensor,
            sensor_mod.AulaParentTasksSensor,
            sensor_mod.AulaPostsSummarySensor,
        ):
            attrs = sensor_cls(coord, entry).extra_state_attributes
            blob = json.dumps(attrs, ensure_ascii=False)
            self.assertNotIn("20304050", blob.replace(" ", ""))
            self.assertNotIn("rsvp_phone", blob)
            self.assertNotIn("sms_rsvp_href", blob)
            self.assertNotIn("sms:", blob.lower())
        parent_blob = json.dumps(sensor_mod.AulaParentTasksSensor(coord, entry).extra_state_attributes, ensure_ascii=False)
        self.assertIn("1234AB", parent_blob)
        self.assertIn("54321", parent_blob)

        self.assertTrue(
            {"message", "location", "description"}.issubset(cal_mod.AulaSmartCalendar._unrecorded_attributes)
        )
        cal = cal_mod.AulaSmartCalendar(coord, entry)
        events = {ev.uid: ev for ev in cal._build_events()}
        ev = events["rsvp_1"]
        for field in (ev.summary, ev.description or "", ev.location or ""):
            self.assertNotIn("20304050", field.replace(" ", ""))
            self.assertNotIn("RSVP tlf", field)
        ev_mp = events["mp_phone_1"]
        self.assertNotIn("20304050", (ev_mp.description or "").replace(" ", ""))
        self.assertIn("Beløb: 65 kr.", ev_mp.description or "")
        self.assertIn("MobilePay Box: 1234AB", ev.description or "")
        self.assertIn("MobilePay Box: 54321", events["mp_box_num"].description or "")

        todo_items = {ti.uid: ti for ti in todo_mod.AulaParentTasksTodo(coord, entry).todo_items}
        todo_item = todo_items["rsvp_1"]
        for field in (todo_item.summary, todo_item.description or ""):
            self.assertNotIn("20304050", field.replace(" ", ""))
            self.assertNotIn("SMS/Tlf", field)
        todo_mp = todo_items["mp_phone_1"]
        self.assertNotIn("20304050", (todo_mp.description or "").replace(" ", ""))
        self.assertIn("Beløb: 65 kr.", todo_mp.description or "")
        self.assertIn("MobilePay Box: 1234AB", todo_item.description or "")
        self.assertIn("MobilePay Box: 54321", todo_items["mp_box_num"].description or "")

        class _FakeStates:
            def get(self, eid):
                return SimpleNamespace(
                    entity_id=eid,
                    state="Kommet",
                    attributes={
                        "comment": "Ring far på 20 30 40 50",
                        "location": "Legeplads (tlf 20304050)",
                        "exitWith": "Mormor (20304050)",
                    },
                )

            def async_all(self, _d=None):
                return []

        hass = SimpleNamespace(states=_FakeStates())
        statuses = collector.collect_children_status(
            hass,
            [{"name": "Emil", "sensor_entity_id": "sensor.emil", "calendar_entity_id": "", "institution_type": "school"}],
        )
        self.assertNotIn("20304050", (statuses[0]["comment"] or "").replace(" ", ""))
        self.assertNotIn("20304050", (statuses[0]["location"] or "").replace(" ", ""))
        self.assertEqual(statuses[0]["picked_up_short"], "Mormor")

        rich = asyncio.run(rich_mod.async_collect_rich_data(hass, coord))
        self.assertEqual(
            rich["rsvp_contacts"],
            {
                "rsvp_1": {
                    "rsvp_phone": "+4520304050",
                    "sms_rsvp_href": "sms:+4520304050?body=Ja%20tak",
                }
            },
        )
        self.assertEqual(rich["mobilepay_contacts"], {"mp_phone_1": "20304050"})
        dismissed_blob = json.dumps(rich["dismissed_items"], ensure_ascii=False)
        self.assertNotIn("99887766", dismissed_blob.replace(" ", ""))
        posts_blob = json.dumps(rich["posts"], ensure_ascii=False)
        self.assertNotIn("20304050", posts_blob.replace(" ", ""))


if __name__ == "__main__":
    unittest.main()
