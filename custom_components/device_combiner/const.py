"""Constants for Device Combiner."""
from __future__ import annotations

DOMAIN = "device_combiner"

CONF_NAME = "name"
CONF_KIND = "kind"
CONF_DEVICES = "devices"
CONF_EXTRAS = "extras"
CONF_HIDE_PARTS = "hide_parts"
CONF_HIDDEN = "hidden"
CONF_POWER_ON_WAIT = "power_on_wait"
DEFAULT_POWER_ON_WAIT = 60  # seconds; a TV woken by Wake-on-LAN can take ~40
CONF_MEDIA_SOURCES = "media_sources"

KIND_MEDIA_PLAYER = "media_player"
KIND_LIGHT = "light"
KIND_SWITCH = "switch"
KIND_CLIMATE = "climate"
KIND_FAN = "fan"
KIND_COVER = "cover"
KINDS = [KIND_MEDIA_PLAYER, KIND_LIGHT, KIND_CLIMATE, KIND_FAN, KIND_COVER, KIND_SWITCH]

# Roles. "Each in order" roles use every entity listed; the others use the
# first one that is available, so later ones are fallbacks.
ROLE_POWER_ON = "power_on"
ROLE_POWER_OFF = "power_off"
ROLE_POWER_STATE = "power_state"
ROLE_SOURCE = "source"
ROLE_VOLUME = "volume"
ROLE_MEDIA = "media"
ROLE_BRIGHTNESS = "brightness"
ROLE_COLOR = "color"
ROLE_TEMPERATURE = "temperature"
ROLE_CURRENT_TEMPERATURE = "current_temperature"
ROLE_HUMIDITY = "humidity"
ROLE_HVAC_MODE = "hvac_mode"
ROLE_FAN_MODE = "fan_mode"
ROLE_SPEED = "speed"
ROLE_OSCILLATE = "oscillate"
ROLE_PRESET = "preset"
ROLE_OPEN = "open"
ROLE_CLOSE = "close"
ROLE_STOP = "stop"
ROLE_POSITION = "position"
ROLE_OPEN_STATE = "open_state"

EACH_IN_ORDER = {ROLE_POWER_ON, ROLE_POWER_OFF, ROLE_OPEN, ROLE_CLOSE, ROLE_STOP}

# What each role accepts.
_SWITCHING = ["switch", "light", "input_boolean", "media_player", "remote", "fan", "climate", "script",
              "scene", "button", "input_button"]
_PRESSING = ["cover", "button", "input_button", "script", "scene", "switch", "input_boolean"]
_SELECTS = ["select", "input_select"]
_NUMBERS = ["number", "input_number"]
ROLE_DOMAINS: dict[str, list[str]] = {
    ROLE_POWER_ON: _SWITCHING,
    ROLE_POWER_OFF: _SWITCHING,
    ROLE_POWER_STATE: ["media_player", "binary_sensor", "switch", "light", "input_boolean", "device_tracker",
                       "remote", "fan", "climate"],
    ROLE_SOURCE: ["media_player", *_SELECTS],
    ROLE_VOLUME: ["media_player", *_NUMBERS],
    ROLE_MEDIA: ["media_player"],
    ROLE_BRIGHTNESS: ["light", *_NUMBERS],
    ROLE_COLOR: ["light"],
    ROLE_TEMPERATURE: ["climate", *_NUMBERS],
    ROLE_CURRENT_TEMPERATURE: ["sensor", "climate"],
    ROLE_HUMIDITY: ["sensor", "climate"],
    ROLE_HVAC_MODE: ["climate", *_SELECTS],
    ROLE_FAN_MODE: ["climate", *_SELECTS],
    ROLE_SPEED: ["fan", *_NUMBERS, *_SELECTS],
    ROLE_OSCILLATE: ["fan", "switch", "input_boolean"],
    ROLE_PRESET: ["fan", *_SELECTS],
    ROLE_OPEN: _PRESSING,
    ROLE_CLOSE: _PRESSING,
    ROLE_STOP: _PRESSING,
    ROLE_POSITION: ["cover", *_NUMBERS, "sensor"],
    ROLE_OPEN_STATE: ["cover", "binary_sensor", "switch", "input_boolean"],
}

KIND_ROLES: dict[str, list[str]] = {
    KIND_MEDIA_PLAYER: [ROLE_POWER_ON, ROLE_POWER_OFF, ROLE_POWER_STATE, ROLE_SOURCE, ROLE_VOLUME, ROLE_MEDIA],
    KIND_LIGHT: [ROLE_POWER_ON, ROLE_POWER_OFF, ROLE_POWER_STATE, ROLE_BRIGHTNESS, ROLE_COLOR],
    KIND_CLIMATE: [ROLE_POWER_ON, ROLE_POWER_OFF, ROLE_POWER_STATE, ROLE_HVAC_MODE, ROLE_TEMPERATURE,
                   ROLE_CURRENT_TEMPERATURE, ROLE_HUMIDITY, ROLE_FAN_MODE],
    KIND_FAN: [ROLE_POWER_ON, ROLE_POWER_OFF, ROLE_POWER_STATE, ROLE_SPEED, ROLE_OSCILLATE, ROLE_PRESET],
    KIND_COVER: [ROLE_OPEN, ROLE_CLOSE, ROLE_STOP, ROLE_POSITION, ROLE_OPEN_STATE],
    KIND_SWITCH: [ROLE_POWER_ON, ROLE_POWER_OFF, ROLE_POWER_STATE],
}
# Kinds whose next step (an input, a colour, a mode) may need to wait for the device to wake.
KINDS_WITH_WAIT = {KIND_MEDIA_PLAYER, KIND_LIGHT, KIND_CLIMATE, KIND_FAN}

# Extras: entities of other devices shown on the combined device.
EXTRA_DOMAINS = ["sensor", "binary_sensor", "number", "input_number", "select", "input_select",
                 "switch", "input_boolean", "button", "input_button"]
EXTRA_PLATFORM = {
    "sensor": "sensor", "binary_sensor": "binary_sensor",
    "number": "number", "input_number": "number",
    "select": "select", "input_select": "select",
    "switch": "switch", "input_boolean": "switch",
    "button": "button", "input_button": "button",
}

MISSING = ("unavailable", "unknown")
OFF_STATES = ("off", "standby", "not_home", "unavailable", "unknown")
