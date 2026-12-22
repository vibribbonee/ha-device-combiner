"""Numbers of other devices (a TV's backlight, say), shown on the combined device."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import MirrorEntity, mirrors_for


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(MirrorNumber(entry.runtime_data, e) for e in mirrors_for(entry.runtime_data, "number"))


class MirrorNumber(MirrorEntity, NumberEntity):
    def _attr(self, key, default):
        state = self.source_state
        value = state.attributes.get(key) if state else None
        return default if value is None else value

    @property
    def native_value(self) -> float | None:
        state = self.source_state
        try:
            return float(state.state) if state else None
        except ValueError:
            return None

    native_min_value = property(lambda self: float(self._attr("min", 0)))
    native_max_value = property(lambda self: float(self._attr("max", 100)))
    native_step = property(lambda self: float(self._attr("step", 1)))
    native_unit_of_measurement = property(lambda self: self._attr("unit_of_measurement", None))

    @property
    def mode(self) -> NumberMode:
        try:
            return NumberMode(self._attr("mode", "auto"))
        except ValueError:
            return NumberMode.AUTO

    async def async_set_native_value(self, value: float) -> None:
        await self.combiner.async_call(self.source, "set_value", {"value": value})
