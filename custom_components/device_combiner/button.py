"""Buttons of other devices, shown on the combined device."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import MirrorEntity, mirrors_for


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(MirrorButton(entry.runtime_data, e) for e in mirrors_for(entry.runtime_data, "button"))


class MirrorButton(MirrorEntity, ButtonEntity):
    @property
    def device_class(self):
        state = self.source_state
        return state.attributes.get("device_class") if state else None

    async def async_press(self) -> None:
        await self.combiner.async_call(self.source, "press")
