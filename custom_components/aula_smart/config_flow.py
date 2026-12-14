"""Zero-YAML Config Flow, Reconfigure Flow, and Options Flow for Aula Smart (Local)."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .aula_collector import discover_aula_children
from .const import (
    ALL_GEAR_RULES,
    CONF_CHILD_SENSOR,
    CONF_CHILDREN,
    CONF_ENABLE_POSTS,
    CONF_ENABLED_GEAR_RULES,
    CONF_ENGINE_URL,
    CONF_EVENING_FLIP_HOUR,
    CONF_SCAN_INTERVAL,
    CONF_USE_ONNX_GATE,
    DEFAULT_ENGINE_URLS,
    DEFAULT_EVENING_FLIP_HOUR,
    DEFAULT_GEAR_RULES,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .engine_client import AulaLocalEngineClient, EngineConnectionError
from .slug_helpers import (
    build_children_from_sensors as _build_children_from_sensors,
    validate_engine_url,
)


class AulaSmartConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle plug-and-play config flow and reconfigure flow for Aula Smart (Local)."""

    VERSION = 1

    def __init__(self) -> None:
        self._engine_url: str = DEFAULT_ENGINE_URLS[0]
        self._parser_version: str = ""
        self._discovered: list[dict[str, str]] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 1: Auto-detect or confirm local aula-local-engine URL."""
        errors: dict[str, str] = {}

        if user_input is not None:
            url = validate_engine_url(user_input.get(CONF_ENGINE_URL))
            if url is None:
                errors["base"] = "invalid_url"
            else:
                self._engine_url = url
                await self.async_set_unique_id(f"{DOMAIN}_{url}")
                self._abort_if_unique_id_configured()
                session = async_get_clientsession(self.hass)
                client = AulaLocalEngineClient(session, url, timeout_seconds=8.0)
                try:
                    health = await client.async_health()
                except EngineConnectionError:
                    errors["base"] = "cannot_connect"
                else:
                    self._parser_version = health.parser_version
                    self._discovered = discover_aula_children(self.hass)
                    return await self.async_step_children()
        else:
            # Auto-probe local Supervisor / Docker defaults so HAOS users click once
            session = async_get_clientsession(self.hass)
            for candidate in DEFAULT_ENGINE_URLS:
                try:
                    await AulaLocalEngineClient(
                        session, candidate, timeout_seconds=2.0
                    ).async_health()
                except EngineConnectionError:
                    continue
                self._engine_url = candidate
                break

        schema = vol.Schema(
            {
                vol.Required(CONF_ENGINE_URL, default=self._engine_url): str,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
            description_placeholders={
                "addon_url": "https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FDKAnord%2Faula-local-engine",
                "docker_url": "https://github.com/DKAnord/aula-local-engine",
            },
        )

    async def async_step_children(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Step 2: Pick auto-discovered Aula integration children & options."""
        errors: dict[str, str] = {}

        if user_input is not None:
            selected_sensors = list(user_input.get("selected_sensors") or [])
            children = _build_children_from_sensors(selected_sensors, self._discovered)
            await self.async_set_unique_id(f"{DOMAIN}_{self._engine_url}")
            self._abort_if_unique_id_configured()
            title = (
                "Aula Smart (Local)"
                if children
                else "Aula Smart (Local Engine)"
            )
            return self.async_create_entry(
                title=title,
                data={
                    CONF_ENGINE_URL: self._engine_url,
                    CONF_CHILDREN: children,
                },
                options={
                    CONF_EVENING_FLIP_HOUR: int(
                        user_input.get(
                            CONF_EVENING_FLIP_HOUR, DEFAULT_EVENING_FLIP_HOUR
                        )
                    ),
                    CONF_ENABLE_POSTS: bool(
                        user_input.get(CONF_ENABLE_POSTS, False)
                    ),
                    CONF_USE_ONNX_GATE: False,
                    CONF_ENABLED_GEAR_RULES: list(
                        user_input.get(CONF_ENABLED_GEAR_RULES, DEFAULT_GEAR_RULES)
                    ),
                    CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL,
                },
            )

        default_sensors = [c[CONF_CHILD_SENSOR] for c in self._discovered]
        schema = vol.Schema(
            {
                vol.Optional(
                    "selected_sensors", default=default_sensors
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor", multiple=True)
                ),
                vol.Optional(
                    CONF_EVENING_FLIP_HOUR, default=DEFAULT_EVENING_FLIP_HOUR
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=12, max=22, step=1, mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Optional(CONF_ENABLE_POSTS, default=False): bool,
                vol.Optional(
                    CONF_ENABLED_GEAR_RULES, default=DEFAULT_GEAR_RULES
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            selector.SelectOptionDict(value=k, label=v)
                            for k, v in ALL_GEAR_RULES.items()
                        ],
                        multiple=True,
                        mode=selector.SelectSelectorMode.LIST,
                    )
                ),
            }
        )
        return self.async_show_form(
            step_id="children",
            data_schema=schema,
            errors=errors,
            description_placeholders={
                "parser_version": self._parser_version or "local",
                "discovered_count": str(len(self._discovered)),
            },
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Allow updating engine_url or children without deleting the integration."""
        reconfigure_entry = self._get_reconfigure_entry()
        existing_children = list(
            reconfigure_entry.options.get(CONF_CHILDREN)
            or reconfigure_entry.data.get(CONF_CHILDREN)
            or []
        )
        current_url = str(
            reconfigure_entry.data.get(CONF_ENGINE_URL) or DEFAULT_ENGINE_URLS[0]
        )
        default_sensors = [
            str(c[CONF_CHILD_SENSOR])
            for c in existing_children
            if isinstance(c, dict) and c.get(CONF_CHILD_SENSOR)
        ]
        discovered = discover_aula_children(self.hass)
        errors: dict[str, str] = {}

        if user_input is not None:
            url = validate_engine_url(user_input.get(CONF_ENGINE_URL))
            selected_sensors = list(user_input.get("selected_sensors") or [])
            children = _build_children_from_sensors(
                selected_sensors, discovered, existing=existing_children
            )
            if url is None:
                errors["base"] = "invalid_url"
            else:
                new_uid = f"{DOMAIN}_{url}"
                if any(
                    e.entry_id != reconfigure_entry.entry_id and e.unique_id == new_uid
                    for e in self._async_current_entries()
                ):
                    return self.async_abort(reason="already_configured")
                session = async_get_clientsession(self.hass)
                try:
                    await AulaLocalEngineClient(
                        session, url, timeout_seconds=8.0
                    ).async_health()
                except EngineConnectionError:
                    errors["base"] = "cannot_connect"
                else:
                    title = (
                        "Aula Smart (Local)"
                        if children
                        else "Aula Smart (Local Engine)"
                    )
                    update_kwargs: dict[str, Any] = {
                        "unique_id": new_uid,
                        "title": title,
                        "data_updates": {
                            CONF_ENGINE_URL: url,
                            CONF_CHILDREN: children,
                        },
                    }
                    if CONF_CHILDREN in reconfigure_entry.options:
                        update_kwargs["options"] = {
                            k: v
                            for k, v in reconfigure_entry.options.items()
                            if k != CONF_CHILDREN
                        }
                    return self.async_update_reload_and_abort(
                        reconfigure_entry,
                        **update_kwargs,
                    )
            current_url = str(user_input.get(CONF_ENGINE_URL) or current_url)
            default_sensors = selected_sensors

        schema = vol.Schema(
            {
                vol.Required(CONF_ENGINE_URL, default=current_url): str,
                vol.Optional(
                    "selected_sensors", default=default_sensors
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="sensor", multiple=True)
                ),
            }
        )
        return self.async_show_form(
            step_id="reconfigure", data_schema=schema, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> AulaSmartOptionsFlow:
        """Return options flow handler."""
        return AulaSmartOptionsFlow(config_entry)


class AulaSmartOptionsFlow(config_entries.OptionsFlow):
    """Runtime options flow for Aula Smart (Local)."""

    def __init__(self, config_entry: config_entries.ConfigEntry | None = None) -> None:
        self._entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage options in UI."""
        entry = self._entry if self._entry is not None else self.config_entry
        if user_input is not None:
            cleaned = {
                CONF_EVENING_FLIP_HOUR: int(
                    user_input.get(CONF_EVENING_FLIP_HOUR, DEFAULT_EVENING_FLIP_HOUR)
                ),
                CONF_SCAN_INTERVAL: int(
                    user_input.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
                ),
                CONF_ENABLE_POSTS: bool(user_input.get(CONF_ENABLE_POSTS, False)),
                CONF_USE_ONNX_GATE: bool(user_input.get(CONF_USE_ONNX_GATE, False)),
                CONF_ENABLED_GEAR_RULES: list(
                    user_input.get(CONF_ENABLED_GEAR_RULES, DEFAULT_GEAR_RULES)
                ),
            }
            return self.async_create_entry(title="", data=cleaned)

        opts = entry.options
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_EVENING_FLIP_HOUR,
                    default=int(opts.get(CONF_EVENING_FLIP_HOUR, DEFAULT_EVENING_FLIP_HOUR)),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=12, max=22, step=1, mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Optional(
                    CONF_SCAN_INTERVAL,
                    default=int(opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
                ): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=5, max=120, step=5, mode=selector.NumberSelectorMode.BOX
                    )
                ),
                vol.Optional(
                    CONF_ENABLE_POSTS,
                    default=bool(opts.get(CONF_ENABLE_POSTS, False)),
                ): bool,
                vol.Optional(
                    CONF_USE_ONNX_GATE,
                    default=bool(opts.get(CONF_USE_ONNX_GATE, False)),
                ): bool,
                vol.Optional(
                    CONF_ENABLED_GEAR_RULES,
                    default=list(opts.get(CONF_ENABLED_GEAR_RULES, DEFAULT_GEAR_RULES)),
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            selector.SelectOptionDict(value=k, label=v)
                            for k, v in ALL_GEAR_RULES.items()
                        ],
                        multiple=True,
                        mode=selector.SelectSelectorMode.LIST,
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
