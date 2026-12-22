"""Binary sensors of other devices, shown on the combined device."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import MirrorEntity, mirrors_for


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(MirrorBinarySensor(entry.runtime_data, e)
                       for e in mirrors_for(entry.runtime_data, "binary_sensor"))


class MirrorBinarySensor(MirrorEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool | None:
        state = self.source_state
        return state.state == "on" if state else None

    @property
    def device_class(self):
        state = self.source_state
        return state.attributes.get("device_class") if state else None
