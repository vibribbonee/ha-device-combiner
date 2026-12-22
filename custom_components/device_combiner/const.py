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
KINDS = [KIND_MEDIA_PLAYER, KIND_LIGHT, KIND_SWITCH]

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

EACH_IN_ORDER = {ROLE_POWER_ON, ROLE_POWER_OFF}

# What each role accepts.
_SWITCHING = ["switch", "light", "input_boolean", "media_player", "remote", "fan", "script", "scene",
              "button", "input_button"]
ROLE_DOMAINS: dict[str, list[str]] = {
    ROLE_POWER_ON: _SWITCHING,
    ROLE_POWER_OFF: _SWITCHING,
    ROLE_POWER_STATE: ["media_player", "binary_sensor", "switch", "light", "input_boolean", "device_tracker",
                       "remote", "fan"],
    ROLE_SOURCE: ["media_player", "select", "input_select"],
    ROLE_VOLUME: ["media_player", "number", "input_number"],
    ROLE_MEDIA: ["media_player"],
    ROLE_BRIGHTNESS: ["light", "number", "input_number"],
    ROLE_COLOR: ["light"],
}

KIND_ROLES: dict[str, list[str]] = {
    KIND_MEDIA_PLAYER: [ROLE_POWER_ON, ROLE_POWER_OFF, ROLE_POWER_STATE, ROLE_SOURCE, ROLE_VOLUME, ROLE_MEDIA],
    KIND_LIGHT: [ROLE_POWER_ON, ROLE_POWER_OFF, ROLE_POWER_STATE, ROLE_BRIGHTNESS, ROLE_COLOR],
    KIND_SWITCH: [ROLE_POWER_ON, ROLE_POWER_OFF, ROLE_POWER_STATE],
}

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
