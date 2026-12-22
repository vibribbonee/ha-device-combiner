"""A TV made of Wake-on-LAN, the TV, a soundbar, a streamer and a backlight setting."""
from __future__ import annotations

import pytest
from homeassistant.core import ServiceCall
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.device_combiner.const import DOMAIN

WOL = "switch.tv_wake"
TV = "media_player.tv"
BAR = "media_player.soundbar"
STREAMER = "media_player.streamer"
BACKLIGHT = "number.tv_backlight"
COMBINED = "media_player.living_room_tv"

TV_ON = {"source": "Live TV", "source_list": ["Live TV", "HDMI 1", "HDMI 2"], "volume_level": 0.1,
         "supported_features": 2048 | 4 | 8 | 1024, "friendly_name": "TV"}


class Parts:
    """Fake parts that change state when called, and a log of the calls."""

    def __init__(self, hass) -> None:
        self.hass = hass
        self.log: list[tuple] = []
        self.tv_wakes_on_lan = False

    def set(self, entity_id, state, **attrs):
        self.hass.states.async_set(entity_id, state, attrs)

    def install(self):
        hass = self.hass

        async def media(call: ServiceCall):
            for entity_id in _ids(call):
                self.log.append((entity_id, call.service, {k: v for k, v in call.data.items() if k != "entity_id"}))
                state = hass.states.get(entity_id)
                attrs = dict(state.attributes) if state else {}
                if call.service == "turn_on" and entity_id == TV:
                    self.set(TV, "on", **TV_ON)
                elif call.service == "turn_off":
                    self.set(entity_id, "off", friendly_name=attrs.get("friendly_name", entity_id))
                elif call.service == "volume_set":
                    self.set(entity_id, state.state, **{**attrs, "volume_level": call.data["volume_level"]})
                elif call.service == "select_source":
                    self.set(entity_id, state.state, **{**attrs, "source": call.data["source"]})

        for service in ("turn_on", "turn_off", "volume_set", "volume_mute", "select_source", "media_play",
                        "media_pause", "select_sound_mode"):
            hass.services.async_register("media_player", service, media)

        async def switch(call: ServiceCall):
            for entity_id in _ids(call):
                self.log.append((entity_id, call.service, {}))
                self.set(entity_id, "on" if call.service == "turn_on" else "off")
                if entity_id == WOL and call.service == "turn_on" and self.tv_wakes_on_lan:
                    # The TV answers a moment after the magic packet.
                    hass.loop.call_later(0.05, lambda: self.set(TV, "on", **TV_ON))

        hass.services.async_register("switch", "turn_on", switch)
        hass.services.async_register("switch", "turn_off", switch)

        async def number(call: ServiceCall):
            for entity_id in _ids(call):
                self.log.append((entity_id, "set_value", {"value": call.data["value"]}))
                state = hass.states.get(entity_id)
                self.set(entity_id, str(call.data["value"]), **state.attributes)

        hass.services.async_register("number", "set_value", number)

    def calls(self, entity_id=None):
        return [c for c in self.log if entity_id is None or c[0] == entity_id]


def _ids(call):
    ids = call.data.get("entity_id", [])
    return [ids] if isinstance(ids, str) else list(ids)


@pytest.fixture
def parts(hass):
    registry = er.async_get(hass)
    for entity_id in (WOL, TV, BAR, STREAMER, BACKLIGHT):
        domain, object_id = entity_id.split(".")
        registry.async_get_or_create(domain, "demo", object_id, suggested_object_id=object_id)
    p = Parts(hass)
    p.set(WOL, "off")
    p.set(TV, "off", friendly_name="TV")
    p.set(BAR, "on", volume_level=0.3, is_volume_muted=False, supported_features=4 | 8 | 1024,
          sound_mode="Music", sound_mode_list=["Music", "Movie"], friendly_name="Soundbar")
    p.set(STREAMER, "idle", supported_features=1 | 16384 | 512, friendly_name="Streamer")
    p.set(BACKLIGHT, "40", min=0, max=100, step=1, friendly_name="TV Backlight")
    return p


async def _setup(hass, parts, **extra):
    data = {"kind": "media_player", "power_on": [WOL, TV], "power_state": [TV], "source": [TV],
            "volume": [BAR, TV], "media": [STREAMER], "media_sources": ["HDMI 2"], "power_on_wait": 2,
            "extras": [BACKLIGHT], "hide_parts": True, **extra}
    entry = MockConfigEntry(domain=DOMAIN, title="Living room TV", data=data)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    parts.install()
    return entry


def _entity(hass, entity_id):
    return hass.data["entity_components"][entity_id.split(".")[0]].get_entity(entity_id)


async def test_off_tv_is_off_not_unavailable(hass, parts):
    parts.set(TV, "unavailable")
    await _setup(hass, parts)
    state = hass.states.get(COMBINED)
    assert state.state == "off", "an unreachable TV that Wake-on-LAN can wake reads as off"


async def test_turn_on_wakes_then_waits_then_picks_the_input(hass, parts):
    parts.set(TV, "unavailable")
    await _setup(hass, parts, power_on=[WOL])  # only the packet: the TV answers later
    parts.tv_wakes_on_lan = True
    await _entity(hass, COMBINED).async_select_source("HDMI 2")
    await hass.async_block_till_done()
    order = [(c[0], c[1]) for c in parts.calls()]
    assert order == [(WOL, "turn_on"), (TV, "select_source")], "the input goes to the TV once it is on"
    assert hass.states.get(COMBINED).attributes["source"] == "HDMI 2"


async def test_inputs_stay_listed_while_off(hass, parts):
    parts.set(TV, "on", **TV_ON)
    await _setup(hass, parts)
    parts.set(TV, "unavailable")  # off and unreachable: no inputs, no features
    await hass.async_block_till_done()
    state = hass.states.get(COMBINED)
    assert state.state == "off"
    assert state.attributes["source_list"] == TV_ON["source_list"], "an input can be picked to turn it on"


async def test_volume_goes_to_the_soundbar_with_the_tv_as_fallback(hass, parts):
    parts.set(TV, "on", **TV_ON)
    await _setup(hass, parts)
    assert hass.states.get(COMBINED).attributes["volume_level"] == 0.3
    await _entity(hass, COMBINED).async_set_volume_level(0.5)
    assert parts.calls(BAR)[-1][1:] == ("volume_set", {"volume_level": 0.5})

    parts.set(BAR, "unavailable")
    await hass.async_block_till_done()
    assert hass.states.get(COMBINED).attributes["volume_level"] == 0.1
    await _entity(hass, COMBINED).async_set_volume_level(0.2)
    assert parts.calls(TV)[-1][1:] == ("volume_set", {"volume_level": 0.2})


async def test_media_from_the_streamer_player_that_is_on(hass, parts):
    # A streamer with a Cast player ("off" while nothing is cast) and an Android TV one that's on.
    cast = "media_player.streamer_cast"
    er.async_get(hass).async_get_or_create("media_player", "demo", "streamer_cast", suggested_object_id="streamer_cast")
    parts.set(cast, "off", friendly_name="Streamer Cast")
    parts.set(STREAMER, "on", app_name="SmartTube", supported_features=1 | 16384 | 512)
    parts.set(TV, "on", **{**TV_ON, "source": "HDMI 2"})
    await _setup(hass, parts, media=[cast, STREAMER])
    assert hass.states.get(COMBINED).attributes["parts"]["media"] == STREAMER
    parts.set(cast, "playing", media_title="A song", supported_features=1 | 16384 | 512)
    await hass.async_block_till_done()
    state = hass.states.get(COMBINED)
    assert state.attributes["parts"]["media"] == cast, "the one playing wins"
    assert state.attributes["media_title"] == "A song"


async def test_sound_mode_from_the_soundbar(hass, parts):
    parts.set(TV, "on", **TV_ON)
    await _setup(hass, parts)
    assert hass.states.get(COMBINED).attributes["sound_mode_list"] == ["Music", "Movie"]


async def test_media_comes_from_the_streamer_only_on_its_input(hass, parts):
    parts.set(TV, "on", **{**TV_ON, "source": "HDMI 2"})
    parts.set(STREAMER, "playing", media_title="A film", supported_features=1 | 16384 | 512)
    await _setup(hass, parts)
    state = hass.states.get(COMBINED)
    assert state.state == "playing"
    assert state.attributes["media_title"] == "A film"
    await _entity(hass, COMBINED).async_media_pause()
    assert parts.calls(STREAMER)[-1][1] == "media_pause"

    parts.set(TV, "on", **TV_ON)  # back on Live TV
    await hass.async_block_till_done()
    state = hass.states.get(COMBINED)
    assert state.state == "on"
    assert "media_title" not in state.attributes


async def test_off_without_off_parts_turns_off_the_tv(hass, parts):
    parts.set(TV, "on", **TV_ON)
    await _setup(hass, parts)
    await _entity(hass, COMBINED).async_turn_off()
    await hass.async_block_till_done()
    assert parts.calls(TV)[-1][1] == "turn_off"
    assert hass.states.get(COMBINED).state == "off"


async def test_extras_are_mirrored_and_parts_hidden(hass, parts):
    entry = await _setup(hass, parts)
    registry = er.async_get(hass)
    mirror = registry.async_get_entity_id("number", DOMAIN, f"{entry.entry_id}_extra_{BACKLIGHT}")
    assert hass.states.get(mirror).state == "40.0"
    await _entity(hass, mirror).async_set_native_value(70)
    assert parts.calls(BACKLIGHT)[-1] == (BACKLIGHT, "set_value", {"value": 70})
    assert registry.async_get(TV).hidden_by == er.RegistryEntryHider.INTEGRATION
    assert registry.async_get(BACKLIGHT).hidden_by == er.RegistryEntryHider.INTEGRATION

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(TV).hidden_by is None, "deleting the device shows its parts again"


async def test_a_part_hidden_by_hand_stays_hidden(hass, parts):
    registry = er.async_get(hass)
    registry.async_update_entity(BAR, hidden_by=er.RegistryEntryHider.USER)
    entry = await _setup(hass, parts)
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(BAR).hidden_by == er.RegistryEntryHider.USER


async def test_turning_on_fails_only_when_every_part_fails(hass, parts):
    from homeassistant.exceptions import HomeAssistantError

    parts.set(TV, "off", friendly_name="TV")
    await _setup(hass, parts, power_on_wait=0)

    async def broken(call):
        raise HomeAssistantError("no route")

    hass.services.async_register("switch", "turn_on", broken)
    await _entity(hass, COMBINED).async_turn_on()  # Wake-on-LAN fails, the TV itself still turns on
    await hass.async_block_till_done()
    assert hass.states.get(COMBINED).state == "on"

    hass.services.async_register("media_player", "turn_on", broken)
    parts.set(TV, "off", friendly_name="TV")
    with pytest.raises(HomeAssistantError):
        await _entity(hass, COMBINED).async_turn_on()


async def test_volume_from_a_number_and_a_part_that_was_deleted(hass, parts):
    parts.set(TV, "on", **TV_ON)
    parts.set("number.amp_volume", "20", min=0, max=80, step=1)
    await _setup(hass, parts, volume=["media_player.gone", "number.amp_volume"], media=[])
    state = hass.states.get(COMBINED)
    assert state.state == "on"
    assert state.attributes["volume_level"] == 0.25, "a missing part is skipped, the number is scaled"
    await _entity(hass, COMBINED).async_set_volume_level(0.5)
    assert parts.calls("number.amp_volume")[-1][2] == {"value": 40}
    await _entity(hass, COMBINED).async_volume_up()
    assert parts.calls("number.amp_volume")[-1][2] == {"value": 41}
