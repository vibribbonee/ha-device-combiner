"""Sensors of other devices, shown on the combined device."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .entity import MirrorEntity, mirrors_for


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(MirrorSensor(entry.runtime_data, e) for e in mirrors_for(entry.runtime_data, "sensor"))


class MirrorSensor(MirrorEntity, SensorEntity):
    @property
    def native_value(self):
        state = self.source_state
        if state is None:
            return None
        kind = state.attributes.get("device_class")
        if kind == "timestamp":
            return dt_util.parse_datetime(state.state)
        if kind == "date":
            return dt_util.parse_date(state.state)
        return state.state

    @property
    def native_unit_of_measurement(self) -> str | None:
        state = self.source_state
        return state.attributes.get("unit_of_measurement") if state else None

    @property
    def device_class(self):
        state = self.source_state
        return state.attributes.get("device_class") if state else None

    @property
    def state_class(self):
        state = self.source_state
        return state.attributes.get("state_class") if state else None

    @property
    def options(self):
        state = self.source_state
        return state.attributes.get("options") if state else None
