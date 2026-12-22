"""The climate, fan and cover outputs."""
from __future__ import annotations

import asyncio

from homeassistant.core import ServiceCall
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_combiner.const import DOMAIN


def _ids(call):
    ids = call.data.get("entity_id", [])
    return [ids] if isinstance(ids, str) else list(ids)


class Fake:
    """Parts that change state when called, and a log of the calls."""

    def __init__(self, hass) -> None:
        self.hass = hass
        self.log: list[tuple] = []

    def set(self, entity_id, state, **attrs):
        self.hass.states.async_set(entity_id, state, attrs)

    def _update(self, entity_id, state=None, **attrs):
        old = self.hass.states.get(entity_id)
        self.hass.states.async_set(entity_id, old.state if state is None else state, {**old.attributes, **attrs})

    def install(self):
        hass = self.hass

        def handler(domain):
            async def handle(call: ServiceCall):
                for entity_id in _ids(call):
                    data = {k: v for k, v in call.data.items() if k != "entity_id"}
                    self.log.append((entity_id, call.service, data))
                    self.apply(domain, entity_id, call.service, data)
            return handle

        services = {
            "switch": ["turn_on", "turn_off"], "input_boolean": ["turn_on", "turn_off"],
            "number": ["set_value"], "select": ["select_option"], "button": ["press"], "script": ["turn_on"],
            "climate": ["turn_on", "turn_off", "set_hvac_mode", "set_temperature", "set_fan_mode"],
            "fan": ["turn_on", "turn_off", "set_percentage", "oscillate", "set_preset_mode"],
            "cover": ["open_cover", "close_cover", "stop_cover", "set_cover_position"],
        }
        for domain, names in services.items():
            for name in names:
                hass.services.async_register(domain, name, handler(domain))

    def apply(self, domain, entity_id, service, data):
        if service in ("turn_on", "turn_off") and domain in ("switch", "input_boolean", "fan"):
            self._update(entity_id, "on" if service == "turn_on" else "off")
        elif service == "set_value":
            self._update(entity_id, str(data["value"]))
        elif service == "select_option":
            self._update(entity_id, data["option"])
        elif domain == "climate":
            if service == "turn_on":
                self._update(entity_id, "cool")
            elif service == "turn_off":
                self._update(entity_id, "off")
            elif service == "set_hvac_mode":
                self._update(entity_id, data["hvac_mode"])
            elif service == "set_temperature":
                self._update(entity_id, temperature=data["temperature"])
        elif domain == "fan" and service == "set_percentage":
            self._update(entity_id, "on" if data["percentage"] else "off", percentage=data["percentage"])
        elif domain == "cover" and service in ("open_cover", "close_cover"):
            self._update(entity_id, "opening" if service == "open_cover" else "closing")

    def calls(self, entity_id=None):
        return [(c[1], c[2]) for c in self.log if entity_id is None or c[0] == entity_id]


async def _setup(hass, fake, title, **data):
    entry = MockConfigEntry(domain=DOMAIN, title=title, data=data)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    fake.install()
    return entry


def _entity(hass, entity_id):
    return hass.data["entity_components"][entity_id.split(".")[0]].get_entity(entity_id)


# ---- climate -------------------------------------------------------------------------------
async def test_air_conditioner_on_an_ir_remote(hass):
    """A plug for power, selects for mode and fan, a number for the temperature, a room sensor."""
    fake = Fake(hass)
    fake.set("switch.ac_plug", "off")
    fake.set("select.ac_mode", "Cool", options=["Cool", "Heat", "Dry", "Fan", "Turbo"])
    fake.set("select.ac_fan", "Auto", options=["Auto", "Low", "High"])
    fake.set("number.ac_temperature", "24", min=16, max=30, step=1)
    fake.set("sensor.room_temperature", "21.5", device_class="temperature")
    await _setup(hass, fake, "Bedroom AC", kind="climate", power_on=["switch.ac_plug"],
                 hvac_mode=["select.ac_mode"], temperature=["number.ac_temperature"],
                 current_temperature=["sensor.room_temperature"], fan_mode=["select.ac_fan"], power_on_wait=0)
    ac = "climate.bedroom_ac"
    state = hass.states.get(ac)
    assert state.state == "off"
    assert state.attributes["hvac_modes"] == ["off", "cool", "heat", "dry", "fan_only"], "Turbo isn't a mode"
    assert state.attributes["current_temperature"] == 21.5
    assert state.attributes["temperature"] == 24
    assert (state.attributes["min_temp"], state.attributes["max_temp"]) == (16, 30)
    assert state.attributes["fan_modes"] == ["Auto", "Low", "High"]

    entity = _entity(hass, ac)
    await entity.async_set_hvac_mode("heat")
    await hass.async_block_till_done()
    assert fake.calls() == [("turn_on", {}), ("select_option", {"option": "Heat"})], "power first, then the mode"
    assert hass.states.get(ac).state == "heat"

    await entity.async_set_temperature(temperature=22.4)
    assert fake.calls("number.ac_temperature")[-1] == ("set_value", {"value": 22})
    await entity.async_set_fan_mode("High")
    assert fake.calls("select.ac_fan")[-1] == ("select_option", {"option": "High"})

    await entity.async_set_hvac_mode("off")
    await hass.async_block_till_done()
    assert fake.calls("switch.ac_plug")[-1] == ("turn_off", {})
    assert hass.states.get(ac).state == "off"


async def test_climate_entity_with_a_better_room_sensor(hass):
    fake = Fake(hass)
    fake.set("climate.ac", "off", hvac_modes=["off", "cool", "heat"], temperature=23, min_temp=16, max_temp=31,
             current_temperature=26, supported_features=1 | 128 | 256)
    fake.set("sensor.room", "20.0")
    await _setup(hass, fake, "AC", kind="climate", temperature=["climate.ac"], current_temperature=["sensor.room"])
    entity = _entity(hass, "climate.ac_2")
    state = hass.states.get("climate.ac_2")
    assert state.attributes["hvac_modes"] == ["off", "cool", "heat"], "modes come from the climate part"
    assert state.attributes["current_temperature"] == 20.0, "the room sensor wins over the unit's own reading"

    await entity.async_set_hvac_mode("heat")
    await hass.async_block_till_done()
    assert fake.calls("climate.ac") == [("turn_on", {}), ("set_hvac_mode", {"hvac_mode": "heat"})]
    await entity.async_set_temperature(temperature=21)
    assert fake.calls("climate.ac")[-1] == ("set_temperature", {"temperature": 21})
    await entity.async_turn_off()
    assert fake.calls("climate.ac")[-1] == ("turn_off", {})


async def test_no_wait_when_nothing_can_say_it_is_on(hass):
    """An IR script turns it on and nothing reports back: the mode is sent straight away."""
    fake = Fake(hass)
    fake.set("script.ac_on", "off")
    fake.set("select.ac_mode", "Cool", options=["Cool", "Heat"])
    await _setup(hass, fake, "AC", kind="climate", power_on=["script.ac_on"], hvac_mode=["select.ac_mode"],
                 power_on_wait=60)
    await asyncio.wait_for(_entity(hass, "climate.ac").async_set_hvac_mode("heat"), 5)
    assert fake.calls() == [("turn_on", {}), ("select_option", {"option": "Heat"})]


# ---- fan -----------------------------------------------------------------------------------
async def test_fan_of_a_plug_a_speed_number_and_a_swing_switch(hass):
    fake = Fake(hass)
    fake.set("switch.fan_plug", "off")
    fake.set("number.fan_speed", "0", min=0, max=3, step=1)
    fake.set("switch.fan_swing", "on")
    await _setup(hass, fake, "Fan", kind="fan", power_on=["switch.fan_plug"], speed=["number.fan_speed"],
                 oscillate=["switch.fan_swing"], power_on_wait=0)
    fan = "fan.fan"
    state = hass.states.get(fan)
    assert state.state == "off", "the swing switch being on doesn't make the fan on"
    assert state.attributes["oscillating"] is True
    assert state.attributes["percentage_step"] == 100 / 3

    entity = _entity(hass, fan)
    await entity.async_set_percentage(50)
    await hass.async_block_till_done()
    assert fake.calls() == [("turn_on", {}), ("set_value", {"value": 2})]
    assert hass.states.get(fan).state == "on"
    assert hass.states.get(fan).attributes["percentage"] == 67

    await entity.async_oscillate(False)
    assert fake.calls("switch.fan_swing")[-1] == ("turn_off", {})
    await entity.async_turn_off()
    assert fake.calls("switch.fan_plug")[-1] == ("turn_off", {})


async def test_fan_of_only_a_select_of_levels(hass):
    fake = Fake(hass)
    fake.set("select.fan_level", "Off", options=["Off", "Low", "Medium", "High"])
    await _setup(hass, fake, "Fan", kind="fan", speed=["select.fan_level"])
    entity = _entity(hass, "fan.fan")
    assert hass.states.get("fan.fan").state == "off"
    await entity.async_set_percentage(40)
    await hass.async_block_till_done()
    assert hass.states.get("select.fan_level").state == "Medium"
    assert hass.states.get("fan.fan").attributes["percentage"] == 66
    await entity.async_turn_off()
    await hass.async_block_till_done()
    assert hass.states.get("select.fan_level").state == "Off"
    await entity.async_turn_on()
    await hass.async_block_till_done()
    assert hass.states.get("select.fan_level").state == "Medium", "on goes back to the last speed"


# ---- cover ---------------------------------------------------------------------------------
async def test_curtains_on_buttons_with_a_contact_sensor(hass):
    fake = Fake(hass)
    fake.set("button.curtain_open", "unknown")
    fake.set("button.curtain_close", "unknown")
    fake.set("script.curtain_stop", "off")
    fake.set("binary_sensor.curtain", "off", device_class="opening")
    await _setup(hass, fake, "Curtains", kind="cover", open=["button.curtain_open"],
                 close=["button.curtain_close"], stop=["script.curtain_stop"], open_state=["binary_sensor.curtain"])
    cover = "cover.curtains"
    state = hass.states.get(cover)
    assert state.state == "closed"
    assert state.attributes["supported_features"] == 1 | 2 | 8, "open, close and stop; no position"

    entity = _entity(hass, cover)
    await entity.async_open_cover()
    await entity.async_stop_cover()
    assert fake.calls() == [("press", {}), ("turn_on", {})]
    fake.set("binary_sensor.curtain", "on", device_class="opening")
    await hass.async_block_till_done()
    assert hass.states.get(cover).state == "open"


async def test_blind_from_a_position_number(hass):
    fake = Fake(hass)
    fake.set("number.blind_position", "0", min=0, max=100, step=1)
    await _setup(hass, fake, "Blind", kind="cover", position=["number.blind_position"])
    entity = _entity(hass, "cover.blind")
    assert hass.states.get("cover.blind").state == "closed"
    await entity.async_set_cover_position(position=30)
    await hass.async_block_till_done()
    state = hass.states.get("cover.blind")
    assert state.state == "open" and state.attributes["current_position"] == 30
    await entity.async_open_cover()
    assert fake.calls()[-1] == ("set_value", {"value": 100})


async def test_garage_door_with_a_separate_contact(hass):
    fake = Fake(hass)
    fake.set("cover.garage", "open", supported_features=1 | 2 | 8)
    fake.set("binary_sensor.garage_contact", "on", device_class="garage_door")
    await _setup(hass, fake, "Garage", kind="cover", position=["cover.garage"],
                 open_state=["binary_sensor.garage_contact"])
    entity = _entity(hass, "cover.garage_2")
    assert hass.states.get("cover.garage_2").state == "open"
    await entity.async_close_cover()
    await hass.async_block_till_done()
    assert fake.calls("cover.garage") == [("close_cover", {})]
    assert hass.states.get("cover.garage_2").state == "closing"


# ---- setup ---------------------------------------------------------------------------------
async def test_setup_suggests_climate_parts(hass):
    config = MockConfigEntry(domain="demo")
    config.add_to_hass(hass)
    devices, entities = dr.async_get(hass), er.async_get(hass)
    ac = devices.async_get_or_create(config_entry_id=config.entry_id, identifiers={("demo", "ac")}, name="AC")
    room = devices.async_get_or_create(config_entry_id=config.entry_id, identifiers={("demo", "room")}, name="Room")
    entities.async_get_or_create("climate", "demo", "ac", device_id=ac.id, suggested_object_id="ac")
    entities.async_get_or_create("sensor", "demo", "room_t", device_id=room.id, suggested_object_id="room_t")
    entities.async_get_or_create("sensor", "demo", "room_h", device_id=room.id, suggested_object_id="room_h")
    hass.states.async_set("climate.ac", "off", {"hvac_modes": ["off", "cool"], "fan_modes": ["auto", "low"]})
    hass.states.async_set("sensor.room_t", "21", {"device_class": "temperature"})
    hass.states.async_set("sensor.room_h", "50", {"device_class": "humidity"})

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {
        "name": "AC", "kind": "climate", "devices": [ac.id, room.id]})
    suggested = {str(key): key.description["suggested_value"] for key in result["data_schema"].schema
                 if key.description}
    assert suggested["hvac_mode"] == suggested["temperature"] == suggested["fan_mode"] == ["climate.ac"]
    assert suggested["current_temperature"] == ["sensor.room_t"]
    assert suggested["humidity"] == ["sensor.room_h"]
    assert "power_on" not in suggested, "a climate entity switches itself"
