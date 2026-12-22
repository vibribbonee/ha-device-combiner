"""Selects of other devices (a picture mode, say), shown on the combined device."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import MirrorEntity, mirrors_for


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(MirrorSelect(entry.runtime_data, e) for e in mirrors_for(entry.runtime_data, "select"))


class MirrorSelect(MirrorEntity, SelectEntity):
    @property
    def options(self) -> list[str]:
        state = self.source_state
        return list(state.attributes.get("options") or []) if state else []

    @property
    def current_option(self) -> str | None:
        state = self.source_state
        return state.state if state and state.state in self.options else None

    async def async_select_option(self, option: str) -> None:
        await self.combiner.async_call(self.source, "select_option", {"option": option})
