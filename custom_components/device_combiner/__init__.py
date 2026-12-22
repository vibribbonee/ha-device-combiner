"""Device Combiner: one device made of the parts of several."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .combiner import Combiner
from .const import (
    CONF_HIDDEN,
    CONF_HIDE_PARTS,
    KIND_CLIMATE,
    KIND_COVER,
    KIND_FAN,
    KIND_LIGHT,
    KIND_MEDIA_PLAYER,
    KIND_SWITCH,
)

MIRROR_PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.NUMBER, Platform.SELECT,
                    Platform.SENSOR, Platform.SWITCH]
MAIN_PLATFORM = {KIND_MEDIA_PLAYER: Platform.MEDIA_PLAYER, KIND_LIGHT: Platform.LIGHT,
                 KIND_SWITCH: Platform.SWITCH, KIND_CLIMATE: Platform.CLIMATE, KIND_FAN: Platform.FAN,
                 KIND_COVER: Platform.COVER}


def _platforms(combiner: Combiner) -> list[Platform]:
    return sorted({MAIN_PLATFORM[combiner.kind], *MIRROR_PLATFORMS})


def _sync_hidden(hass: HomeAssistant, entry: ConfigEntry, wanted: list[str]) -> None:
    """Hide the parts in use; un-hide what this entry hid but no longer uses.

    Only entities that were visible are hidden, and only those are un-hidden
    later, so a choice made by hand in the entity settings is never undone.
    """
    registry = er.async_get(hass)
    hidden = set(entry.data.get(CONF_HIDDEN, []))
    for entity_id in hidden - set(wanted):
        entity = registry.async_get(entity_id)
        if entity and entity.hidden_by == er.RegistryEntryHider.INTEGRATION:
            registry.async_update_entity(entity_id, hidden_by=None)
        hidden.discard(entity_id)
    for entity_id in wanted:
        entity = registry.async_get(entity_id)
        if entity and entity.hidden_by is None:
            registry.async_update_entity(entity_id, hidden_by=er.RegistryEntryHider.INTEGRATION)
            hidden.add(entity_id)
    if hidden != set(entry.data.get(CONF_HIDDEN, [])):
        hass.config_entries.async_update_entry(entry, data={**entry.data, CONF_HIDDEN: sorted(hidden)})


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    combiner = Combiner(hass, entry)
    entry.runtime_data = combiner
    _sync_hidden(hass, entry, combiner.parts if combiner.config.get(CONF_HIDE_PARTS, True) else [])
    combiner.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, _platforms(combiner))
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, _platforms(entry.runtime_data))


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Show the parts again when the combined device is deleted."""
    registry = er.async_get(hass)
    for entity_id in entry.data.get(CONF_HIDDEN, []):
        entity = registry.async_get(entity_id)
        if entity and entity.hidden_by == er.RegistryEntryHider.INTEGRATION:
            registry.async_update_entity(entity_id, hidden_by=None)
