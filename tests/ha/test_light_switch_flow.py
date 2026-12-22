"""The light and switch outputs, and the setup forms."""
from __future__ import annotations

from homeassistant.core import ServiceCall
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_combiner.const import DOMAIN

STRIP = "light.strip"
DIMMER = "number.panel_brightness"
PLUG_A = "switch.plug_a"
PLUG_B = "switch.plug_b"


def _ids(call):
    ids = call.data.get("entity_id", [])
    return [ids] if isinstance(ids, str) else list(ids)


def _install(hass, log):
    async def light(call: ServiceCall):
        for entity_id in _ids(call):
            data = {k: v for k, v in call.data.items() if k != "entity_id"}
            log.append((entity_id, call.service, data))
            attrs = dict(hass.states.get(entity_id).attributes)
            attrs.update(data)
            hass.states.async_set(entity_id, "on" if call.service == "turn_on" else "off", attrs)

    async def number(call: ServiceCall):
        for entity_id in _ids(call):
            log.append((entity_id, "set_value", {"value": call.data["value"]}))
            hass.states.async_set(entity_id, str(call.data["value"]), hass.states.get(entity_id).attributes)

    async def switch(call: ServiceCall):
        for entity_id in _ids(call):
            log.append((entity_id, call.service, {}))
            hass.states.async_set(entity_id, "on" if call.service == "turn_on" else "off")

    hass.services.async_register("light", "turn_on", light)
    hass.services.async_register("light", "turn_off", light)
    hass.services.async_register("number", "set_value", number)
    hass.services.async_register("switch", "turn_on", switch)
    hass.services.async_register("switch", "turn_off", switch)


async def _setup(hass, data, title="Desk"):
    entry = MockConfigEntry(domain=DOMAIN, title=title, data=data)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    log: list = []
    _install(hass, log)
    return entry, log


def _entity(hass, entity_id):
    return hass.data["entity_components"][entity_id.split(".")[0]].get_entity(entity_id)


async def test_light_brightness_from_a_number_and_colour_from_a_strip(hass):
    hass.states.async_set(STRIP, "off", {"supported_color_modes": ["hs", "color_temp"], "color_mode": None})
    hass.states.async_set(DIMMER, "0", {"min": 0, "max": 100, "step": 1})
    await _setup(hass, {"kind": "light", "color": [STRIP], "brightness": [DIMMER], "power_on_wait": 0})
    light = "light.desk"
    assert hass.states.get(light).state == "off"
    assert set(hass.states.get(light).attributes["supported_color_modes"]) == {"hs", "color_temp"}
    entity = _entity(hass, light)
    log: list = []
    _install(hass, log)
    await entity.async_turn_on(brightness=128, hs_color=(30, 50))
    await hass.async_block_till_done()
    assert (DIMMER, "set_value", {"value": 50}) in log, "brightness goes to the number, scaled"
    assert (STRIP, "turn_on", {"hs_color": (30, 50)}) in log, "colour goes to the strip, switched on once"
    assert [c for c in log if c[0] == STRIP and c[1] == "turn_on"] == [(STRIP, "turn_on", {"hs_color": (30, 50)})]
    state = hass.states.get(light)
    assert state.state == "on" and state.attributes["brightness"] == 128

    await entity.async_turn_off()
    assert log[-1] == (STRIP, "turn_off", {})


async def test_light_of_one_onoff_plug(hass):
    hass.states.async_set(PLUG_A, "off")
    _, log = await _setup(hass, {"kind": "light", "power_on": [PLUG_A], "power_on_wait": 0}, title="Lamp")
    assert hass.states.get("light.lamp").attributes["supported_color_modes"] == ["onoff"]
    await _entity(hass, "light.lamp").async_turn_on()
    assert log == [(PLUG_A, "turn_on", {})]
    await _entity(hass, "light.lamp").async_turn_off()
    assert log[-1] == (PLUG_A, "turn_off", {}), "without off parts, the on part is switched off"


async def test_switch_turns_on_every_plug_in_order(hass):
    hass.states.async_set(PLUG_A, "off")
    hass.states.async_set(PLUG_B, "off")
    _, log = await _setup(hass, {"kind": "switch", "power_on": [PLUG_A, PLUG_B], "power_off": [PLUG_B, PLUG_A],
                                 "power_state": [PLUG_A], "power_on_wait": 0}, title="Desk power")
    switch = "switch.desk_power"
    await _entity(hass, switch).async_turn_on()
    await hass.async_block_till_done()
    assert [c[0] for c in log] == [PLUG_A, PLUG_B]
    assert hass.states.get(switch).state == "on"
    await _entity(hass, switch).async_turn_off()
    await hass.async_block_till_done()
    assert [c[0] for c in log[2:]] == [PLUG_B, PLUG_A], "off goes in its own order"
    assert hass.states.get(switch).state == "off"


async def test_setup_suggests_parts_from_the_chosen_devices(hass):
    config = MockConfigEntry(domain="demo")
    config.add_to_hass(hass)
    devices, entities = dr.async_get(hass), er.async_get(hass)
    tv = devices.async_get_or_create(config_entry_id=config.entry_id, identifiers={("demo", "tv")}, name="TV")
    bar = devices.async_get_or_create(config_entry_id=config.entry_id, identifiers={("demo", "bar")}, name="Bar")
    entities.async_get_or_create("media_player", "demo", "tv", device_id=tv.id, suggested_object_id="tv")
    entities.async_get_or_create("media_player", "demo", "bar", device_id=bar.id, suggested_object_id="bar")
    hass.states.async_set("media_player.tv", "on", {"supported_features": 2048 | 4})
    hass.states.async_set("media_player.bar", "on", {"supported_features": 4})

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {
        "name": "  ", "kind": "media_player"})
    assert result["errors"] == {"name": "no_name"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {
        "name": "TV", "kind": "media_player", "devices": [tv.id, bar.id]})
    assert result["step_id"] == "roles"
    suggested = {str(key): key.description["suggested_value"] for key in result["data_schema"].schema
                 if key.description}
    assert suggested["source"] == ["media_player.tv"]
    assert suggested["volume"] == ["media_player.bar", "media_player.tv"], "the soundbar first, the TV as fallback"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"power_on_wait": 30})
    assert result["errors"] == {"base": "no_parts"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {
        "source": ["media_player.tv"], "volume": ["media_player.bar", "media_player.tv"], "power_on_wait": 30})
    assert result["step_id"] == "extras"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"hide_parts": True})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "TV"
    assert result["data"]["volume"] == ["media_player.bar", "media_player.tv"]


async def test_configure_can_clear_a_role(hass):
    hass.states.async_set(PLUG_A, "off")
    hass.states.async_set(PLUG_B, "off")
    entry, _ = await _setup(hass, {"kind": "switch", "power_on": [PLUG_A], "power_state": [PLUG_B],
                                   "power_on_wait": 0, "hide_parts": True})
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {
        "power_on": [PLUG_A]})  # a switch has no next step, so no wait field
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"hide_parts": False})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    combiner = hass.config_entries.async_get_entry(entry.entry_id).runtime_data
    assert combiner.roles["power_state"] == [], "a cleared role stays cleared"
