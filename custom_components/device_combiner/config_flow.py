"""Set up a combined device: name and type, which part does what, extras."""
from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector

from .const import (
    CONF_DEVICES,
    CONF_EXTRAS,
    CONF_HIDE_PARTS,
    CONF_KIND,
    CONF_MEDIA_SOURCES,
    CONF_NAME,
    CONF_POWER_ON_WAIT,
    DEFAULT_POWER_ON_WAIT,
    DOMAIN,
    EXTRA_DOMAINS,
    KIND_CLIMATE,
    KIND_COVER,
    KIND_FAN,
    KIND_LIGHT,
    KIND_MEDIA_PLAYER,
    KIND_ROLES,
    KINDS,
    KINDS_WITH_WAIT,
    ROLE_BRIGHTNESS,
    ROLE_CLOSE,
    ROLE_COLOR,
    ROLE_CURRENT_TEMPERATURE,
    ROLE_DOMAINS,
    ROLE_FAN_MODE,
    ROLE_HUMIDITY,
    ROLE_HVAC_MODE,
    ROLE_MEDIA,
    ROLE_OPEN,
    ROLE_OPEN_STATE,
    ROLE_OSCILLATE,
    ROLE_POSITION,
    ROLE_POWER_ON,
    ROLE_POWER_STATE,
    ROLE_PRESET,
    ROLE_SOURCE,
    ROLE_SPEED,
    ROLE_STOP,
    ROLE_TEMPERATURE,
    ROLE_VOLUME,
)

_VOLUME_SET = MediaPlayerEntityFeature.VOLUME_SET
_SELECT_SOURCE = MediaPlayerEntityFeature.SELECT_SOURCE


def _entities(domains: list[str], multiple: bool = True) -> selector.EntitySelector:
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=domains, multiple=multiple))


def _suggest(value) -> dict | None:
    return {"suggested_value": value} if value not in (None, "", []) else None


def suggest_roles(hass: HomeAssistant, kind: str, devices: list[str]) -> dict[str, list[str]]:
    """A first guess at who does what, from the entities of the chosen devices."""
    registry = er.async_get(hass)
    entities = [e.entity_id for device in devices for e in er.async_entries_for_device(registry, device)
                if not e.disabled_by and e.entity_category is None]

    def of(*domains):
        return [e for e in entities if e.split(".", 1)[0] in domains]

    def features(entity_id: str) -> int:
        state = hass.states.get(entity_id)
        return int(state.attributes.get("supported_features", 0)) if state else 0

    def attr(entity_id: str, key: str):
        state = hass.states.get(entity_id)
        return state.attributes.get(key) if state else None

    def named(entities: list[str], *words: str) -> list[str]:
        return [e for e in entities if any(w in e for w in words)]

    suggestions: dict[str, list[str]] = {}
    if kind == KIND_MEDIA_PLAYER:
        players = of("media_player")
        sources = [p for p in players if features(p) & _SELECT_SOURCE] or players[:1]
        main = sources[0] if sources else None
        wake = [e for e in of("switch", "button")
                if (entry := registry.async_get(e)) and entry.platform == "wake_on_lan"]
        suggestions[ROLE_POWER_ON] = wake + ([main] if main else [])
        suggestions[ROLE_POWER_STATE] = [main] if main else []
        suggestions[ROLE_SOURCE] = [main] if main else []
        # Another player that sets volume (a soundbar) first, the main one as the fallback.
        others = [p for p in players if p != main and features(p) & _VOLUME_SET]
        suggestions[ROLE_VOLUME] = others + ([main] if main and features(main) & _VOLUME_SET else [])
        suggestions[ROLE_MEDIA] = [p for p in players if p != main and p not in others]
    elif kind == KIND_LIGHT:
        lights = of("light")
        suggestions[ROLE_COLOR] = lights[:1]
        suggestions[ROLE_BRIGHTNESS] = [e for e in of("number") if "bright" in e or "backlight" in e][:1]
        suggestions[ROLE_POWER_ON] = of("switch")[:1]
    elif kind == KIND_CLIMATE:
        climates = of("climate")[:1]
        selects = of("select", "input_select")
        sensors = of("sensor")
        suggestions[ROLE_HVAC_MODE] = climates or named(selects, "mode")[:1]
        suggestions[ROLE_TEMPERATURE] = climates or named(of("number", "input_number"), "temp")[:1]
        suggestions[ROLE_CURRENT_TEMPERATURE] = [e for e in sensors if attr(e, "device_class") == "temperature"][:1]
        suggestions[ROLE_HUMIDITY] = [e for e in sensors if attr(e, "device_class") == "humidity"][:1]
        suggestions[ROLE_FAN_MODE] = [e for e in climates if attr(e, "fan_modes")] or named(selects, "fan")[:1]
        if not climates:
            suggestions[ROLE_POWER_ON] = of("switch")[:1]
    elif kind == KIND_FAN:
        fans = of("fan")[:1]
        selects = of("select", "input_select")
        suggestions[ROLE_SPEED] = fans or named(of("number", "input_number") + selects, "speed")[:1]
        suggestions[ROLE_OSCILLATE] = ([e for e in fans if attr(e, "oscillating") is not None]
                                       or named(of("switch"), "oscillat", "swing")[:1])
        suggestions[ROLE_PRESET] = [e for e in fans if attr(e, "preset_modes")] or named(selects, "preset", "mode")[:1]
        if not fans:
            suggestions[ROLE_POWER_ON] = [e for e in of("switch") if e not in suggestions[ROLE_OSCILLATE]][:1]
    elif kind == KIND_COVER:
        covers = of("cover")[:1]
        pressers = of("button", "input_button", "script", "switch")
        suggestions[ROLE_OPEN] = [] if covers else named(pressers, "open", "up")[:1]
        suggestions[ROLE_CLOSE] = [] if covers else named(pressers, "close", "down")[:1]
        suggestions[ROLE_STOP] = [] if covers else named(pressers, "stop")[:1]
        suggestions[ROLE_POSITION] = covers or named(of("number", "input_number", "sensor"), "position")[:1]
        suggestions[ROLE_OPEN_STATE] = [e for e in of("binary_sensor") if attr(e, "device_class") in (
            "door", "window", "opening", "garage_door")][:1]
    else:
        switches = of("switch", "input_boolean")[:1]
        suggestions[ROLE_POWER_ON] = switches
        suggestions[ROLE_POWER_STATE] = switches
    return {role: value for role, value in suggestions.items() if value}


def _roles_schema(kind: str, current: dict) -> vol.Schema:
    fields: dict = {}
    for role in KIND_ROLES[kind]:
        fields[vol.Optional(role, description=_suggest(current.get(role)))] = _entities(ROLE_DOMAINS[role])
    if kind == KIND_MEDIA_PLAYER:
        fields[vol.Optional(CONF_MEDIA_SOURCES, description=_suggest(current.get(CONF_MEDIA_SOURCES)))] = (
            selector.TextSelector(selector.TextSelectorConfig(multiple=True)))
    if kind in KINDS_WITH_WAIT:
        fields[vol.Optional(CONF_POWER_ON_WAIT, default=current.get(CONF_POWER_ON_WAIT, DEFAULT_POWER_ON_WAIT))] = (
            selector.NumberSelector(selector.NumberSelectorConfig(
                min=0, max=180, step=1, unit_of_measurement="s", mode=selector.NumberSelectorMode.BOX)))
    return vol.Schema(fields)


def _extras_schema(current: dict) -> vol.Schema:
    return vol.Schema({
        vol.Optional(CONF_EXTRAS, description=_suggest(current.get(CONF_EXTRAS))): _entities(EXTRA_DOMAINS),
        vol.Optional(CONF_HIDE_PARTS, default=current.get(CONF_HIDE_PARTS, True)): selector.BooleanSelector(),
    })


def _clean(user_input: dict) -> dict:
    return {k: v for k, v in user_input.items() if v not in (None, "", [])}


def _check_roles(kind: str, data: dict) -> dict[str, str]:
    if not any(data.get(role) for role in KIND_ROLES[kind]):
        return {"base": "no_parts"}
    return {}


class DeviceCombinerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors = {}
        if user_input is not None:
            name = str(user_input.get(CONF_NAME, "")).strip()
            if not name:
                errors[CONF_NAME] = "no_name"
            else:
                self._data = {CONF_NAME: name, CONF_KIND: user_input[CONF_KIND]}
                self._devices = list(user_input.get(CONF_DEVICES) or [])
                return await self.async_step_roles()
        return self.async_show_form(step_id="user", errors=errors, data_schema=vol.Schema({
            vol.Required(CONF_NAME, default=(user_input or {}).get(CONF_NAME, "")): selector.TextSelector(),
            vol.Required(CONF_KIND, default=(user_input or {}).get(CONF_KIND, KIND_MEDIA_PLAYER)):
                selector.SelectSelector(selector.SelectSelectorConfig(
                    options=KINDS, translation_key="kind", mode=selector.SelectSelectorMode.LIST)),
            vol.Optional(CONF_DEVICES): selector.DeviceSelector(selector.DeviceSelectorConfig(multiple=True)),
        }))

    async def async_step_roles(self, user_input: dict[str, Any] | None = None):
        kind = self._data[CONF_KIND]
        errors = {}
        if user_input is not None:
            roles = _clean(user_input)
            errors = _check_roles(kind, roles)
            if not errors:
                self._data.update(roles)
                return await self.async_step_extras()
            current = roles
        else:
            current = suggest_roles(self.hass, kind, getattr(self, "_devices", []))
        return self.async_show_form(step_id="roles", data_schema=_roles_schema(kind, current), errors=errors,
                                    description_placeholders={"name": self._data[CONF_NAME]})

    async def async_step_extras(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            self._data.update(_clean(user_input))
            self._data.setdefault(CONF_HIDE_PARTS, False)
            return self.async_create_entry(title=self._data.pop(CONF_NAME), data=self._data)
        return self.async_show_form(step_id="extras", data_schema=_extras_schema({}))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return DeviceCombinerOptionsFlow()


class DeviceCombinerOptionsFlow(config_entries.OptionsFlow):
    def __init__(self) -> None:
        self._options: dict[str, Any] = {}

    def _current(self) -> dict:
        return {**self.config_entry.data, **self.config_entry.options}

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        kind = self.config_entry.data[CONF_KIND]
        errors = {}
        if user_input is not None:
            roles = _clean(user_input)
            errors = _check_roles(kind, roles)
            if not errors:
                self._options = roles
                return await self.async_step_extras()
        current = _clean(user_input) if user_input else self._current()
        return self.async_show_form(step_id="init", errors=errors, data_schema=_roles_schema(kind, current))

    async def async_step_extras(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            options = {**self._options, **_clean(user_input)}
            options.setdefault(CONF_HIDE_PARTS, False)
            return self.async_create_entry(title="", data=options)
        return self.async_show_form(step_id="extras", data_schema=_extras_schema(self._current()))
