"""Coordinator with content-hash watchdog and .storage last-good persistence."""

from __future__ import annotations

from datetime import timedelta
import hashlib
import inspect
import json
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .aula_collector import async_collect_reconcile_and_snapshot
from .const import (
    COMPLETED_RETENTION_DAYS, CONF_CHILD_SENSOR, CONF_CHILDREN, CONF_ENABLE_POSTS,
    CONF_ENABLED_GEAR_RULES, CONF_EVENING_FLIP_HOUR, CONF_SCAN_INTERVAL, CONF_USE_ONNX_GATE,
    DEFAULT_EVENING_FLIP_HOUR, DEFAULT_GEAR_RULES, DEFAULT_SCAN_INTERVAL, DOMAIN,
    MAX_ACTION_ID_LENGTH, MAX_DRAFT_ITEMS, MAX_NOTE_TEXT_CHARS, MAX_NOTES_STORED,
    STORAGE_VERSION,
)
from .diagnostics import sanitize_last_error
from .engine_client import AulaLocalEngineClient, EngineConnectionError, EngineHealth
from .rich_data import extract_sleep_by_child, format_sleep_summary
from .storage_helpers import (
    cap_id_map as _cap_id_map,
    merge_manual_actions as _merge_manual_actions,
    normalize_confirmed_draft_items,
    with_live_snapshot as _with_live_snapshot,
)

_LOGGER = logging.getLogger(__name__)
_MAX_MANUAL_ACTIONS = MAX_NOTES_STORED * 3


class AulaSmartCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinates local skole-parser analysis with last-good persistence."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: AulaLocalEngineClient) -> None:
        self.entry, self.client = entry, client
        try:
            self._store: Store[dict[str, Any]] = Store(
                hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}", owner=entry
            )
        except TypeError:
            self._store = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._last_input_hash: str | None = None
        self._last_good: dict[str, Any] | None = None
        self._last_snapshot: dict[str, Any] | None = None
        self._had_week_plans: dict[str, bool] = {}
        self._last_health: EngineHealth | None = None
        self._notes: list[dict[str, Any]] = []
        self._completed_ids: dict[str, str] = {}
        self._dismissed_ids: dict[str, str] = {}
        self._manual_actions: list[dict[str, Any]] = []
        self._force_seq = 0
        self._handled_force_seq = 0
        self._unsub_state: CALLBACK_TYPE | None = None
        self._unsub_debounce: CALLBACK_TYPE | None = None
        self.active_platforms: list[str] = []
        scan_minutes = int(self._opt(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        init_kwargs: dict[str, Any] = {
            "name": f"{DOMAIN}_{entry.entry_id}",
            "update_interval": timedelta(minutes=max(5, scan_minutes)),
        }
        if "config_entry" in inspect.signature(DataUpdateCoordinator.__init__).parameters:
            init_kwargs["config_entry"] = entry
        super().__init__(hass, _LOGGER, **init_kwargs)

    def _opt(self, key: str, default: Any) -> Any:
        return self.entry.options[key] if key in self.entry.options else self.entry.data.get(key, default)

    @property
    def children_cfg(self) -> list[dict[str, Any]]:
        raw = self._opt(CONF_CHILDREN, [])
        return [c for c in raw if isinstance(c, dict)] if isinstance(raw, list) else []

    @property
    def last_health(self) -> EngineHealth | None: return self._last_health

    @property
    def completed_ids(self) -> dict[str, str]: return self._completed_ids

    @property
    def dismissed_ids(self) -> dict[str, str]: return self._dismissed_ids

    @property
    def manual_actions(self) -> list[dict[str, Any]]: return self._manual_actions

    def active_actions(self, key: str = "actions") -> list[dict[str, Any]]:
        """Return unfiltered coordinator actions excluding persistently dismissed IDs."""
        return [a for a in ((self.data or {}).get(key) or []) if str(a.get("id") or "") not in self._dismissed_ids]

    async def async_load_storage(self) -> None:
        """Restore last-good result, notes, completed/dismissed marks, and manual actions."""
        try:
            stored = await self._store.async_load()
        except ValueError:
            _LOGGER.warning("Invalid Aula Smart storage data, starting with empty defaults")
            return
        except Exception:
            # A refresh writes the entire snapshot. Do not overwrite unread state.
            raise ConfigEntryNotReady("Could not read Aula Smart storage. Retry setup.") from None
        if not isinstance(stored, dict):
            return
        if isinstance(stored.get("last_good"), dict):
            self._last_good = stored["last_good"]
        if isinstance(stored.get("last_snapshot"), dict):
            self._last_snapshot = stored["last_snapshot"]
        if isinstance(stored.get("had_week_plans"), dict):
            self._had_week_plans = {str(k).lower(): bool(v) for k, v in stored["had_week_plans"].items()}
        if isinstance(stored.get("notes"), list):
            self._notes = [n for n in stored["notes"] if isinstance(n, dict)][-MAX_NOTES_STORED:]
        if isinstance(stored.get("completed_ids"), dict):
            self._completed_ids = _cap_id_map({str(k): str(v) for k, v in stored["completed_ids"].items()})
        if isinstance(stored.get("dismissed_ids"), dict):
            self._dismissed_ids = _cap_id_map({str(k): str(v) for k, v in stored["dismissed_ids"].items()})
        if isinstance(stored.get("manual_actions"), list):
            self._manual_actions = [a for a in stored["manual_actions"] if isinstance(a, dict)][-_MAX_MANUAL_ACTIONS:]
        self._prune_storage()

    async def async_save_storage(self) -> None:
        """Persist last-good data, snapshot, notes, completed/dismissed marks, and manual actions."""
        self._prune_storage()
        await self._store.async_save({
            "last_good": self._last_good, "last_snapshot": self._last_snapshot,
            "had_week_plans": self._had_week_plans,
            "notes": self._notes[-MAX_NOTES_STORED:], "completed_ids": self._completed_ids,
            "dismissed_ids": self._dismissed_ids, "manual_actions": self._manual_actions[-_MAX_MANUAL_ACTIONS:],
        })

    def setup_listeners(self) -> None:
        """Attach debounced state watchers on configured Aula integration sensors."""
        if not self.children_cfg:
            return
        entity_ids = [str(c.get(CONF_CHILD_SENSOR)) for c in self.children_cfg if c.get(CONF_CHILD_SENSOR)]
        if self.hass.states.get("binary_sensor.aula_aulamessage"):
            entity_ids.append("binary_sensor.aula_aulamessage")
        if not entity_ids:
            return

        @callback
        def _on_source_change(_event: Event) -> None:
            if self._unsub_debounce:
                self._unsub_debounce()
            self._unsub_debounce = async_call_later(self.hass, 5.0, self._trigger_debounced_refresh)

        self._unsub_state = async_track_state_change_event(self.hass, entity_ids, _on_source_change)

    @callback
    def _trigger_debounced_refresh(self, _now: Any) -> None:
        self._unsub_debounce = None
        self.hass.async_create_task(self.async_request_refresh())

    def teardown_listeners(self) -> None:
        """Remove listeners on unload."""
        for attr in ("_unsub_state", "_unsub_debounce"):
            if (unsub := getattr(self, attr)):
                unsub()
                setattr(self, attr, None)

    @property
    def _force_next(self) -> bool:
        return self._force_seq > self._handled_force_seq

    @_force_next.setter
    def _force_next(self, value: bool) -> None:
        if value:
            self._force_seq += 1
        else:
            self._handled_force_seq = self._force_seq

    async def async_force_refresh(self) -> None:
        """Bypass input-hash cache and re-run local analysis immediately."""
        self._force_seq += 1
        await self.async_refresh()

    async def async_add_note(
        self, *, note_id: str, text: str, title: str | None = None,
        child: str | None = None, is_ocr: bool = False,
    ) -> None:
        """Store a parsed slip/manual note and trigger immediate reconciliation."""
        entry: dict[str, Any] = {
            "id": note_id[:MAX_ACTION_ID_LENGTH],
            "publishedAt": dt_util.now().isoformat(),
            "text": text[:MAX_NOTE_TEXT_CHARS],
            "isOcr": is_ocr,
        }
        if title:
            entry["title"] = title[:140]
        if child:
            entry["child"] = child[:80]
        self._notes = [*(n for n in self._notes if n.get("id") != entry["id"]), entry][-MAX_NOTES_STORED:]
        await self.async_save_storage()
        await self.async_force_refresh()

    async def async_save_confirmed_draft(
        self, *, title: str | None = None, child: str | None = None,
        is_ocr: bool = False, items: list[Any],
    ) -> int:
        """Persist user-confirmed slip draft items and refresh entities immediately."""
        normalized = normalize_confirmed_draft_items(
            items[:MAX_DRAFT_ITEMS], title=title, child=child, is_ocr=is_ocr, today_iso=dt_util.now().date().isoformat()
        )
        if not normalized:
            return 0
        new_ids = {item["id"] for item in normalized}
        for aid in new_ids:
            self._dismissed_ids.pop(aid, None)
        self._manual_actions = [
            *(a for a in self._manual_actions if str(a.get("id") or "") not in new_ids), *normalized
        ][-_MAX_MANUAL_ACTIONS:]
        if isinstance(self.data, dict):
            self.data = _merge_manual_actions(self.data, self._manual_actions)
        await self.async_save_storage()
        await self.async_force_refresh()
        return len(normalized)

    async def async_set_completed(self, action_id: str, completed: bool) -> None:
        """Persist checkbox completion state for a native HA todo item."""
        aid = str(action_id).strip()
        if not aid or len(aid) > MAX_ACTION_ID_LENGTH:
            return
        if completed:
            self._completed_ids[aid] = dt_util.now().date().isoformat()
            self._completed_ids = _cap_id_map(self._completed_ids)
        else:
            self._completed_ids.pop(aid, None)
        await self.async_save_storage()
        self.async_update_listeners()

    async def async_set_dismissed(self, action_id: str, dismissed: bool) -> None:
        """Persist dismissed/hidden state for an extracted action (capped at MAX_DISMISSED_IDS)."""
        aid = str(action_id).strip()
        if not aid or len(aid) > MAX_ACTION_ID_LENGTH:
            raise ValueError("action_id must be 1..128 characters")
        if dismissed:
            self._dismissed_ids.pop(aid, None)
            self._dismissed_ids[aid] = dt_util.now().date().isoformat()
            self._dismissed_ids = _cap_id_map(self._dismissed_ids)
        else:
            self._dismissed_ids.pop(aid, None)
        await self.async_save_storage()
        self.async_update_listeners()

    def _prune_storage(self) -> None:
        cutoff = (dt_util.now().date() - timedelta(days=COMPLETED_RETENTION_DAYS)).isoformat()
        self._completed_ids = _cap_id_map({k: v for k, v in self._completed_ids.items() if v >= cutoff})
        self._dismissed_ids = _cap_id_map({k: v for k, v in self._dismissed_ids.items() if v >= cutoff})
        self._manual_actions = [
            a for a in self._manual_actions
            if str(a.get("date") or a.get("deadline") or a.get("saved_at") or cutoff)[:10] >= cutoff
        ][-_MAX_MANUAL_ACTIONS:]

    async def _async_update_data(self) -> dict[str, Any]:
        target_force_seq = self._force_seq
        is_forced = target_force_seq > self._handled_force_seq
        if not self.children_cfg:
            today_iso = dt_util.now().date().isoformat()
            try:
                health = await self.client.async_health()
                self._last_health = health
            except EngineConnectionError as err:
                safe_err = sanitize_last_error(err) or "engine_error"
                if self._last_good is not None and self._last_good.get("engine_only") is True:
                    return {
                        **self._last_good,
                        "engine_degraded": True,
                        "last_error": safe_err,
                    }
                raise UpdateFailed(safe_err) from None
            engine_only_data = {
                "ok": True,
                "engine_only": True,
                "parserVersion": health.parser_version,
                "today": today_iso,
                "activeDay": today_iso,
                "activeDayLabel": "I dag",
                "actions": [],
                "husk": [],
                "parentTasks": [],
                "postSummaries": [],
                "children": [],
                "children_status": [],
                "lessonsByDate": {},
                "updated": dt_util.now().isoformat(),
                "engine_degraded": False,
                "source_unavailable": False,
                "last_error": None,
                "ocr_available": health.ocr_available,
                "onnx_available": health.onnx_available,
            }
            self._last_good = engine_only_data
            return engine_only_data

        payload, snapshot = await async_collect_reconcile_and_snapshot(
            self.hass, children_cfg=self.children_cfg,
            enabled_gear_rules=list(self._opt(CONF_ENABLED_GEAR_RULES, DEFAULT_GEAR_RULES)),
            evening_flip_hour=int(self._opt(CONF_EVENING_FLIP_HOUR, DEFAULT_EVENING_FLIP_HOUR)),
            enable_posts_messages=bool(self._opt(CONF_ENABLE_POSTS, False)),
            use_onnx_gate=bool(self._opt(CONF_USE_ONNX_GATE, False)),
            notes=self._notes,
        )
        today_iso = str(payload.get("today") or dt_util.now().date().isoformat())
        sleep_map = extract_sleep_by_child(self.hass, self.children_cfg, today_iso)
        for st in snapshot.get("children_status") or []:
            if isinstance(st, dict):
                st["sleep_today"] = format_sleep_summary(sleep_map.get(str(st.get("name") or "")))

        all_unavailable = bool(snapshot.get("all_children_unavailable"))
        any_unavailable = bool(snapshot.get("any_child_unavailable"))
        if self._last_good is not None and (all_unavailable or (any_unavailable and not is_forced)):
            if all_unavailable:
                self._handled_force_seq = max(self._handled_force_seq, target_force_seq)
            _LOGGER.warning("Configured Aula child sensor(s) unavailable; preserving last-good data")
            preserved_snap = self._last_snapshot if isinstance(self._last_snapshot, dict) else snapshot
            return _with_live_snapshot(
                {**self._last_good, "source_unavailable": True}, preserved_snap, self._manual_actions
            )

        current_week_plans = {
            str(c.get("name") or "").lower(): bool(c.get("weekPlans"))
            for c in payload.get("children", [])
            if isinstance(c, dict) and c.get("name")
        }
        prior_had_wp = any(self._had_week_plans.values())
        dropped_wp = [
            name
            for name, had in self._had_week_plans.items()
            if had and name in current_week_plans and not current_week_plans[name]
        ]
        last_good_has_actions = bool((self._last_good or {}).get("actions") or (self._last_good or {}).get("husk"))
        empty_ugeplan_glitch = bool(dropped_wp) and last_good_has_actions

        has_school_content = any(
            c.get("weekPlans") or c.get("timetableLessons") for c in payload.get("children", [])
        )
        has_any_content = bool(
            has_school_content
            or payload.get("notes")
            or self._manual_actions
            or not prior_had_wp
            or ((payload.get("posts") or payload.get("messages")) and not last_good_has_actions)
        )
        if (empty_ugeplan_glitch or not has_any_content) and self._last_good is not None and not is_forced:
            if empty_ugeplan_glitch:
                _LOGGER.warning(
                    "Aula weekPlans unexpectedly empty for %d child(ren); preserving last-good data",
                    len(dropped_wp),
                )
            preserved_snap = self._last_snapshot if (any_unavailable and isinstance(self._last_snapshot, dict)) else snapshot
            return _with_live_snapshot(
                {**self._last_good, "source_unavailable": any_unavailable}, preserved_snap, self._manual_actions
            )

        input_hash = hashlib.sha256(
            json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        currently_degraded = bool((self.data or {}).get("engine_degraded"))
        if (
            not is_forced
            and not currently_degraded
            and self._last_input_hash == input_hash
            and self._last_good is not None
        ):
            if not any_unavailable:
                self._last_snapshot = snapshot
            return _with_live_snapshot(
                {**self._last_good, "source_unavailable": any_unavailable}, snapshot, self._manual_actions
            )

        self._handled_force_seq = max(self._handled_force_seq, target_force_seq)
        try:
            health = await self.client.async_health()
            self._last_health = health
            result = await self.client.async_reconcile(payload)
        except EngineConnectionError as err:
            self._last_input_hash = None
            safe_err = sanitize_last_error(err) or "engine_error"
            if self._last_good is not None:
                _LOGGER.warning("aula-local-engine unreachable (%s); keeping last-good data", safe_err)
                preserved_snap = self._last_snapshot if (any_unavailable and isinstance(self._last_snapshot, dict)) else snapshot
                return _with_live_snapshot(
                    {**self._last_good, "engine_degraded": True, "source_unavailable": any_unavailable, "last_error": safe_err},
                    preserved_snap, self._manual_actions,
                )
            raise UpdateFailed(safe_err) from None

        base_enriched = {
            **result, "updated": dt_util.now().isoformat(), "engine_degraded": False,
            "source_unavailable": any_unavailable, "last_error": None,
            "ocr_available": health.ocr_available, "onnx_available": health.onnx_available,
        }
        enriched = _with_live_snapshot(base_enriched, snapshot, self._manual_actions)
        if not any_unavailable:
            self._last_input_hash, self._last_good = input_hash, base_enriched
            self._last_snapshot = snapshot
            self._had_week_plans = current_week_plans
            await self.async_save_storage()
        return enriched
