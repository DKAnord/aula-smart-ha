"""Native HA To-Do platform for checkable packing lists and parent tasks."""

from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MAX_ACTION_ID_LENGTH
from .coordinator import AulaSmartCoordinator
from .sensor_helpers import device_info, prefix_child_title
from .slug_helpers import (
    action_known_phones,
    iter_unique_child_names,
    mask_phone_numbers,
    public_mobilepay_box,
)


def _action_to_todo(action: dict[str, Any], completed_ids: dict[str, str]) -> TodoItem:
    aid = str(action.get("id") or "").strip()
    known = action_known_phones(action)
    title = mask_phone_numbers(action.get("title") or "Husk", known_phone=known)
    child = str(action.get("child") or "").strip()
    summary = prefix_child_title(child, title)
    raw_due = action.get("deadline") or action.get("date")
    due_date: date | None = None
    if isinstance(raw_due, str) and len(raw_due) >= 10:
        try:
            due_date = date.fromisoformat(raw_due[:10])
        except ValueError:
            due_date = None

    desc_parts: list[str] = []
    time_place = (
        mask_phone_numbers(action["timePlace"], known_phone=known).strip()
        if action.get("timePlace")
        else ""
    )
    if time_place:
        desc_parts.append(f"Tid/sted: {time_place}")
    public_box = public_mobilepay_box(action.get("mobilePayBox") or action.get("mobilepay_box"))
    if public_box:
        amt = f" ({action['amountDkk']} kr.)" if action.get("amountDkk") else ""
        desc_parts.append(f"MobilePay Box: {public_box}{amt}")
    elif action.get("amountDkk"):
        desc_parts.append(f"Beløb: {action['amountDkk']} kr.")
    quote = (
        mask_phone_numbers(action["quote"], known_phone=known).strip()
        if action.get("quote")
        else ""
    )
    if quote:
        desc_parts.append(f"Kilde: {quote}")

    return TodoItem(
        uid=aid,
        summary=summary[:160],
        status=(
            TodoItemStatus.COMPLETED
            if aid in completed_ids
            else TodoItemStatus.NEEDS_ACTION
        ),
        due=due_date,
        description="\n".join(desc_parts) if desc_parts else None,
    )


def _build_todo_items(
    actions: list[Any],
    completed: dict[str, str],
    dismissed: dict[str, str],
    limit: int,
    child_needle: str | None = None,
) -> list[TodoItem]:
    """Convert actions to deduplicated TodoItems, skipping empty/dismissed IDs."""
    items: list[TodoItem] = []
    seen_uids: set[str] = set()
    for action in actions:
        if not isinstance(action, dict):
            continue
        aid = str(action.get("id") or "").strip()
        if not aid or aid in dismissed or aid in seen_uids:
            continue
        if child_needle is not None and str(action.get("child") or "").lower() not in (child_needle, ""):
            continue
        seen_uids.add(aid)
        items.append(_action_to_todo(action, completed))
        if len(items) >= limit:
            break
    return items


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up native checkable To-Do entities (family, parent tasks, and per-child)."""
    coordinator: AulaSmartCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[TodoListEntity] = [
        AulaFamilyPackingTodo(coordinator, entry),
        AulaParentTasksTodo(coordinator, entry),
    ]
    for name in iter_unique_child_names(coordinator.children_cfg):
        entities.append(AulaChildPackingTodo(coordinator, entry, name))
    async_add_entities(entities)


class _BaseAulaTodo(CoordinatorEntity[AulaSmartCoordinator], TodoListEntity):
    _attr_has_entity_name = True
    _attr_supported_features = (
        TodoListEntityFeature.UPDATE_TODO_ITEM
        | getattr(TodoListEntityFeature, "DELETE_TODO_ITEM", 0)
    )

    def __init__(self, coordinator: AulaSmartCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_device_info = device_info(entry)

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Persist completion toggle on action.id across coordinator refreshes."""
        if not item.uid or item.status is None:
            return
        completed = item.status == TodoItemStatus.COMPLETED
        await self.coordinator.async_set_completed(item.uid, completed)

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Persistently dismiss deleted To-Do items across coordinator refreshes."""
        seen: set[str] = set()
        for uid in uids:
            cleaned = str(uid or "").strip()
            if not cleaned or len(cleaned) > MAX_ACTION_ID_LENGTH or cleaned in seen:
                continue
            seen.add(cleaned)
            await self.coordinator.async_set_dismissed(cleaned, True)


class AulaFamilyPackingTodo(_BaseAulaTodo):
    """Combined checkable To-Do packing list for all configured children."""

    _attr_name = "Pakkeliste"
    _attr_icon = "mdi:bag-personal-outline"

    def __init__(self, coordinator: AulaSmartCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_todo_pakkeliste"

    @property
    def todo_items(self) -> list[TodoItem]:
        data = self.coordinator.data or {}
        return _build_todo_items(
            data.get("husk") or [],
            self.coordinator.completed_ids,
            getattr(self.coordinator, "dismissed_ids", {}) or {},
            limit=40,
        )


class AulaParentTasksTodo(_BaseAulaTodo):
    """Checkable To-Do list for parent tasks (RSVPs, payments, forms)."""

    _attr_name = "Forældreopgaver"
    _attr_icon = "mdi:clipboard-list-outline"

    def __init__(self, coordinator: AulaSmartCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_todo_foraeldreopgaver"

    @property
    def todo_items(self) -> list[TodoItem]:
        data = self.coordinator.data or {}
        return _build_todo_items(
            data.get("parentTasks") or [],
            self.coordinator.completed_ids,
            getattr(self.coordinator, "dismissed_ids", {}) or {},
            limit=30,
        )


class AulaChildPackingTodo(_BaseAulaTodo):
    """Checkable To-Do packing list per child."""

    _attr_icon = "mdi:bag-checked"

    def __init__(
        self, coordinator: AulaSmartCoordinator, entry: ConfigEntry, child_name: str
    ) -> None:
        super().__init__(coordinator, entry)
        self._child_name = child_name
        slug = child_name.lower().replace(" ", "_")
        self._attr_name = f"Pakkeliste {child_name}"
        self._attr_unique_id = f"{entry.entry_id}_todo_pakkeliste_{slug}"

    @property
    def todo_items(self) -> list[TodoItem]:
        data = self.coordinator.data or {}
        return _build_todo_items(
            data.get("husk") or [],
            self.coordinator.completed_ids,
            getattr(self.coordinator, "dismissed_ids", {}) or {},
            limit=25,
            child_needle=self._child_name.lower(),
        )
