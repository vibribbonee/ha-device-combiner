"""The combined fan: power, speed, oscillation and presets each from the part that does it.

Speed can come from a fan, a number (its range is 0-100%) or a select of levels
in order ("Low", "Medium", "High"; a first "Off" option means off).
"""
from __future__ import annotations

from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util.percentage import (
    ordered_list_item_to_percentage,
    percentage_to_ordered_list_item,
)

from .combiner import Combiner, fraction, number_range, number_value
from .const import (
    ROLE_OSCILLATE,
    ROLE_POWER_OFF,
    ROLE_POWER_ON,
    ROLE_PRESET,
    ROLE_SPEED,
)
from .entity import MainEntity

_OFF_OPTIONS = ("off", "0", "stop", "none")


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([CombinedFan(entry.runtime_data)])


def _levels(state: State) -> tuple[str | None, list[str]]:
    """A select's off option (if its first one is) and its speed levels, slowest first."""
    options = list(state.attributes.get("options") or [])
    if options and str(options[0]).strip().lower() in _OFF_OPTIONS:
        return options[0], options[1:]
    return None, options


class CombinedFan(MainEntity, FanEntity):
    def __init__(self, combiner: Combiner) -> None:
        super().__init__(combiner)
        self._last_percentage = 100  # what "on" means for a number or select with no power part

    def _speed(self) -> State | None:
        return self.combiner.state(ROLE_SPEED)

    # ---- state ----------------------------------------------------------
    @property
    def percentage(self) -> int | None:
        state = self._speed()
        if state is None:
            return None
        if state.domain == "fan":
            value = state.attributes.get("percentage")
            return None if value is None else int(value)
        if state.domain in ("select", "input_select"):
            off, levels = _levels(state)
            if state.state == off:
                return 0
            return ordered_list_item_to_percentage(levels, state.state) if state.state in levels else None
        part = fraction(state)
        return None if part is None else round(100 * part)

    @property
    def speed_count(self) -> int:
        state = self._speed()
        if state is None:
            return 100
        if state.domain == "fan":
            step = state.attributes.get("percentage_step") or 1
            return max(1, round(100 / float(step)))
        if state.domain in ("select", "input_select"):
            return max(1, len(_levels(state)[1]))
        low, high, step = number_range(state)
        return max(1, min(100, round((high - low) / step)))

    @property
    def is_on(self) -> bool:
        c = self.combiner
        if c._state_parts():
            return c.is_on
        # Nothing reports on or off (a speed number or select): on while it has a speed.
        return bool(self.percentage)

    def _oscillate(self) -> State | None:
        return self.combiner.state(ROLE_OSCILLATE)

    @property
    def oscillating(self) -> bool | None:
        state = self._oscillate()
        if state is None:
            return None
        return bool(state.attributes.get("oscillating")) if state.domain == "fan" else state.state == "on"

    def _preset(self) -> State | None:
        return self.combiner.state(ROLE_PRESET)

    @property
    def preset_modes(self) -> list[str] | None:
        state = self._preset()
        if state is None:
            return None
        return state.attributes.get("preset_modes" if state.domain == "fan" else "options") or None

    @property
    def preset_mode(self) -> str | None:
        state = self._preset()
        if state is None:
            return None
        return state.attributes.get("preset_mode") if state.domain == "fan" else state.state

    @property
    def supported_features(self) -> FanEntityFeature:
        features = FanEntityFeature.TURN_ON | FanEntityFeature.TURN_OFF
        if self._speed() is not None:
            features |= FanEntityFeature.SET_SPEED
        if self._oscillate() is not None:
            features |= FanEntityFeature.OSCILLATE
        if self.preset_modes:
            features |= FanEntityFeature.PRESET_MODE
        return features

    # ---- actions --------------------------------------------------------
    def _power_parts(self, on: bool) -> bool:
        """Whether switching it needs parts other than the speed part itself."""
        c = self.combiner
        speed = self._speed()
        if c.roles.get(ROLE_POWER_ON if on else ROLE_POWER_OFF):
            return True
        return any(speed is None or e != speed.entity_id for e in c._fallback_switches())

    async def _set_speed(self, percentage: int) -> None:
        state = self._speed()
        if state is None:
            return
        c = self.combiner
        if state.domain == "fan":
            await c.async_call(state.entity_id, "set_percentage", {"percentage": percentage})
        elif state.domain in ("select", "input_select"):
            off, levels = _levels(state)
            if not levels:
                return
            if percentage <= 0:
                if off is not None:
                    await c.async_call(state.entity_id, "select_option", {"option": off})
                return
            option = percentage_to_ordered_list_item(levels, min(100, percentage))
            await c.async_call(state.entity_id, "select_option", {"option": option})
        else:
            await c.async_call(state.entity_id, "set_value", {"value": number_value(state, percentage / 100)})

    async def async_turn_on(self, percentage: int | None = None, preset_mode: str | None = None,
                            **kwargs: Any) -> None:
        c = self.combiner
        if not self.is_on and self._power_parts(True):
            await c.async_power(True)
        speed = self._speed()
        if percentage is not None:
            await self._set_speed(percentage)
        elif speed is not None and speed.domain == "fan":
            if speed.state != "on":
                await c.async_call(speed.entity_id, "turn_on")
        elif speed is not None and not self.percentage:
            # A number or select at 0 has no "on": go back to the last speed.
            await self._set_speed(self._last_percentage)
        if preset_mode is not None:
            await self.async_set_preset_mode(preset_mode)

    async def async_turn_off(self, **kwargs: Any) -> None:
        if self.percentage:
            self._last_percentage = self.percentage
        if self._power_parts(False):
            await self.combiner.async_power(False)
            return
        speed = self._speed()
        if speed is not None and speed.domain == "fan":
            await self.combiner.async_call(speed.entity_id, "turn_off")
        else:
            await self._set_speed(0)

    async def async_set_percentage(self, percentage: int) -> None:
        if percentage == 0:
            await self.async_turn_off()
            return
        if not self.is_on and self._power_parts(True):
            await self.combiner.async_power(True)
        await self._set_speed(percentage)

    async def async_oscillate(self, oscillating: bool) -> None:
        state = self._oscillate()
        if state is None:
            return
        if state.domain == "fan":
            await self.combiner.async_call(state.entity_id, "oscillate", {"oscillating": oscillating})
        else:
            await self.combiner.async_call(state.entity_id, "turn_on" if oscillating else "turn_off")

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        state = self._preset()
        if state is None:
            return
        if state.domain == "fan":
            await self.combiner.async_call(state.entity_id, "set_preset_mode", {"preset_mode": preset_mode})
        else:
            await self.combiner.async_call(state.entity_id, "select_option", {"option": preset_mode})
