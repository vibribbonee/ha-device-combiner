"""The combined switch, and switches of other devices shown on the combined device."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import KIND_SWITCH
from .entity import MainEntity, MirrorEntity, mirrors_for


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    combiner = entry.runtime_data
    entities: list = [MirrorSwitch(combiner, e) for e in mirrors_for(combiner, "switch")]
    if combiner.kind == KIND_SWITCH:
        entities.insert(0, CombinedSwitch(combiner))
    async_add_entities(entities)


class CombinedSwitch(MainEntity, SwitchEntity):
    @property
    def is_on(self) -> bool:
        return self.combiner.is_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.combiner.async_power(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.combiner.async_power(False)


class MirrorSwitch(MirrorEntity, SwitchEntity):
    @property
    def is_on(self) -> bool | None:
        state = self.source_state
        return state.state == "on" if state else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.combiner.async_call(self.source, "turn_on")

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.combiner.async_call(self.source, "turn_off")
