"""The combined climate: power, mode, temperature and fan each from the part that does it.

For example an air conditioner on an IR remote: a plug for power, a select for its
mode, a number for its temperature and a room sensor for the temperature it is.
"""
from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ATTR_HVAC_MODE,
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .combiner import Combiner
from .const import (
    ROLE_CURRENT_TEMPERATURE,
    ROLE_FAN_MODE,
    ROLE_HUMIDITY,
    ROLE_HVAC_MODE,
    ROLE_POWER_OFF,
    ROLE_POWER_ON,
    ROLE_TEMPERATURE,
)
from .entity import MainEntity

# Select options that name a mode in other words.
_MODE_WORDS = {"fan": HVACMode.FAN_ONLY, "fan only": HVACMode.FAN_ONLY, "ventilate": HVACMode.FAN_ONLY,
               "dehumidify": HVACMode.DRY, "heat cool": HVACMode.HEAT_COOL, "heat/cool": HVACMode.HEAT_COOL}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([CombinedClimate(entry.runtime_data)])


def _as_mode(text: str) -> HVACMode | None:
    word = str(text).strip().lower().replace("_", " ").replace("-", " ")
    if word in _MODE_WORDS:
        return _MODE_WORDS[word]
    try:
        return HVACMode(word.replace(" ", "_"))
    except ValueError:
        return None


def _float(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class CombinedClimate(MainEntity, ClimateEntity):
    def __init__(self, combiner: Combiner) -> None:
        super().__init__(combiner)

    # ---- which part -----------------------------------------------------
    def _mode_part(self) -> State | None:
        """The mode part, else a climate part in another role (its mode is the device's)."""
        c = self.combiner
        state = c.state(ROLE_HVAC_MODE)
        if state is not None:
            return state
        for role in (ROLE_TEMPERATURE, ROLE_FAN_MODE, ROLE_CURRENT_TEMPERATURE, ROLE_HUMIDITY):
            state = c.state(role)
            if state is not None and state.domain == "climate":
                return state
        return None

    def _modes(self) -> dict[HVACMode, str]:
        """The modes it can run in (not off), and what the part calls each one."""
        part = self._mode_part()
        if part is None:
            return {}
        names = part.attributes.get("hvac_modes" if part.domain == "climate" else "options") or []
        modes: dict[HVACMode, str] = {}
        for name in names:
            mode = _as_mode(name)
            if mode is not None and mode != HVACMode.OFF:
                modes.setdefault(mode, name)
        return modes

    def _can_switch(self) -> bool:
        c = self.combiner
        return bool(c.roles.get(ROLE_POWER_ON) or c._fallback_switches())

    # ---- state ----------------------------------------------------------
    @property
    def temperature_unit(self) -> str:
        return self.hass.config.units.temperature_unit

    @property
    def hvac_modes(self) -> list[HVACMode]:
        # Without a mode part it can still be on or off: "Auto" stands for on.
        return [HVACMode.OFF, *(self._modes() or [HVACMode.AUTO])]

    @property
    def hvac_mode(self) -> HVACMode:
        if not self.combiner.is_on:
            return HVACMode.OFF
        modes = self._modes()
        part = self._mode_part()
        if part is not None:
            mode = _as_mode(part.state)
            if mode in modes:
                return mode
        return next(iter(modes), HVACMode.AUTO)

    @property
    def supported_features(self) -> ClimateEntityFeature:
        features = ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
        if self.combiner.state(ROLE_TEMPERATURE) is not None:
            features |= ClimateEntityFeature.TARGET_TEMPERATURE
        if self.fan_modes:
            features |= ClimateEntityFeature.FAN_MODE
        return features

    def _reading(self, role: str, climate_attr: str) -> float | None:
        state = self.combiner.state(role)
        if state is None:
            part = self._mode_part()
            return _float(part.attributes.get(climate_attr)) if part is not None and part.domain == "climate" else None
        return _float(state.attributes.get(climate_attr) if state.domain == "climate" else state.state)

    @property
    def current_temperature(self) -> float | None:
        return self._reading(ROLE_CURRENT_TEMPERATURE, "current_temperature")

    @property
    def current_humidity(self) -> float | None:
        return self._reading(ROLE_HUMIDITY, "current_humidity")

    @property
    def target_temperature(self) -> float | None:
        state = self.combiner.state(ROLE_TEMPERATURE)
        if state is None:
            return None
        return _float(state.attributes.get("temperature") if state.domain == "climate" else state.state)

    def _temp_limit(self, climate_attr: str, number_attr: str, default: float) -> float:
        state = self.combiner.state(ROLE_TEMPERATURE)
        if state is None:
            return default
        value = _float(state.attributes.get(climate_attr if state.domain == "climate" else number_attr))
        return default if value is None else value

    @property
    def min_temp(self) -> float:
        return self._temp_limit("min_temp", "min", 7)

    @property
    def max_temp(self) -> float:
        return self._temp_limit("max_temp", "max", 35)

    @property
    def target_temperature_step(self) -> float:
        return self._temp_limit("target_temp_step", "step", 0.5)

    def _fan_part(self) -> State | None:
        return self.combiner.state(ROLE_FAN_MODE)

    @property
    def fan_modes(self) -> list[str] | None:
        part = self._fan_part()
        if part is None:
            return None
        return part.attributes.get("fan_modes" if part.domain == "climate" else "options") or None

    @property
    def fan_mode(self) -> str | None:
        part = self._fan_part()
        if part is None:
            return None
        return part.attributes.get("fan_mode") if part.domain == "climate" else part.state

    # ---- actions --------------------------------------------------------
    async def async_turn_on(self) -> None:
        c = self.combiner
        if self._can_switch():
            await c.async_power(True)
        elif (part := self._mode_part()) is not None and part.domain == "climate":
            await c.async_call(part.entity_id, "turn_on")

    async def async_turn_off(self) -> None:
        c = self.combiner
        if c.roles.get(ROLE_POWER_OFF) or c._fallback_switches():
            await c.async_power(False)
        elif (part := self._mode_part()) is not None and part.domain == "climate":
            await c.async_call(part.entity_id, "turn_off")

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            await self.async_turn_off()
            return
        if not self.combiner.is_on:
            await self.async_turn_on()
        name = self._modes().get(hvac_mode)
        part = self._mode_part()
        if name is None or part is None:
            return
        if part.domain == "climate":
            await self.combiner.async_call(part.entity_id, "set_hvac_mode", {"hvac_mode": name})
        else:
            await self.combiner.async_call(part.entity_id, "select_option", {"option": name})

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (mode := kwargs.get(ATTR_HVAC_MODE)) is not None:
            await self.async_set_hvac_mode(mode)
        temperature = kwargs.get(ATTR_TEMPERATURE)
        state = self.combiner.state(ROLE_TEMPERATURE)
        if temperature is None or state is None:
            return
        if state.domain == "climate":
            await self.combiner.async_call(state.entity_id, "set_temperature", {ATTR_TEMPERATURE: temperature})
            return
        step = self.target_temperature_step or 1
        value = max(self.min_temp, min(self.max_temp, round(round(float(temperature) / step) * step, 6)))
        await self.combiner.async_call(state.entity_id, "set_value", {"value": value})

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        part = self._fan_part()
        if part is None:
            return
        if part.domain == "climate":
            await self.combiner.async_call(part.entity_id, "set_fan_mode", {"fan_mode": fan_mode})
        else:
            await self.combiner.async_call(part.entity_id, "select_option", {"option": fan_mode})
