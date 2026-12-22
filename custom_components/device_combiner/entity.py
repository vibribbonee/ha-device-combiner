"""Shared base for the entities of one combined device."""
from __future__ import annotations

from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .combiner import Combiner
from .const import DOMAIN, EXTRA_PLATFORM


class CombinedEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, combiner: Combiner, key: str) -> None:
        self.combiner = combiner
        self._attr_unique_id = f"{combiner.entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, combiner.entry.entry_id)}, name=combiner.entry.title,
            manufacturer="Device Combiner", model="Combined device",
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.combiner.add_listener(self.async_write_ha_state))


class MainEntity(CombinedEntity):
    """The combined device's own control (its media player, light or switch)."""

    _attr_name = None

    def __init__(self, combiner: Combiner) -> None:
        super().__init__(combiner, "main")

    @property
    def available(self) -> bool:
        return self.combiner.available

    @property
    def extra_state_attributes(self) -> dict:
        return {"parts": self.combiner.active_parts()}


class MirrorEntity(CombinedEntity):
    """Another device's entity, shown on the combined device."""

    def __init__(self, combiner: Combiner, source: str) -> None:
        super().__init__(combiner, f"extra_{source}")
        self.source = source
        entry = er.async_get(combiner.hass).async_get(source)
        state = combiner.hass.states.get(source)
        name = (entry and (entry.name or entry.original_name)) or (state and state.name)
        self._attr_name = name or source.split(".", 1)[1].replace("_", " ").capitalize()
        if entry:
            self._attr_icon = entry.icon or entry.original_icon
            self._attr_entity_category = entry.entity_category

    @property
    def source_state(self):
        return self.combiner.hass.states.get(self.source)

    @property
    def available(self) -> bool:
        return self.combiner.usable(self.source) is not None

    @property
    def icon(self) -> str | None:
        state = self.source_state
        return self._attr_icon or (state.attributes.get("icon") if state else None)


def mirrors_for(combiner: Combiner, platform: str):
    """The extras that become entities of this platform."""
    return [e for e in combiner.extras if EXTRA_PLATFORM.get(e.split(".", 1)[0]) == platform]
