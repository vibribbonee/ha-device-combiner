"""The combined light: power, brightness and colour each from the part that does it."""
from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .combiner import Combiner
from .const import ROLE_BRIGHTNESS, ROLE_COLOR, ROLE_POWER_OFF, ROLE_POWER_ON
from .entity import MainEntity

# What light.turn_on takes besides brightness; these go to the colour part.
_COLOR_KEYS = ("hs_color", "rgb_color", "rgbw_color", "rgbww_color", "xy_color", "color_temp_kelvin",
               "white", "effect")
_PASS_KEYS = ("transition", "flash")


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([CombinedLight(entry.runtime_data)])


class CombinedLight(MainEntity, LightEntity):
    def __init__(self, combiner: Combiner) -> None:
        super().__init__(combiner)

    def _color(self) -> State | None:
        return self.combiner.state(ROLE_COLOR)

    def _brightness(self) -> State | None:
        return self.combiner.state(ROLE_BRIGHTNESS) or self._color()

    # ---- state ----------------------------------------------------------
    @property
    def is_on(self) -> bool:
        return self.combiner.is_on

    @property
    def supported_color_modes(self) -> set[ColorMode]:
        color = self._color()
        modes = {ColorMode(m) for m in (color.attributes.get("supported_color_modes") or [])} if color else set()
        modes.discard(ColorMode.ONOFF)
        if modes:
            # With colour modes, brightness is implied.
            if len(modes) > 1:
                modes.discard(ColorMode.BRIGHTNESS)
            return modes
        return {ColorMode.BRIGHTNESS} if self.combiner.state(ROLE_BRIGHTNESS) is not None else {ColorMode.ONOFF}

    @property
    def color_mode(self) -> ColorMode:
        modes = self.supported_color_modes
        color = self._color()
        mode = color.attributes.get("color_mode") if color else None
        if mode in modes:
            return ColorMode(mode)
        return next(iter(sorted(modes)))

    @property
    def supported_features(self) -> LightEntityFeature:
        color = self._color()
        if color is None:
            return LightEntityFeature(0)
        return LightEntityFeature(int(color.attributes.get("supported_features", 0))) & (
            LightEntityFeature.EFFECT | LightEntityFeature.TRANSITION | LightEntityFeature.FLASH)

    @property
    def brightness(self) -> int | None:
        state = self._brightness()
        if state is None or not self.is_on:
            return None
        if state.domain == "light":
            return state.attributes.get(ATTR_BRIGHTNESS)
        try:
            low, high = float(state.attributes.get("min", 0)), float(state.attributes.get("max", 100))
            return round(255 * (float(state.state) - low) / (high - low)) if high > low else None
        except ValueError:
            return None

    def _color_attr(self, key: str) -> Any:
        color = self._color()
        return color.attributes.get(key) if color is not None and self.is_on else None

    hs_color = property(lambda self: self._color_attr("hs_color"))
    rgb_color = property(lambda self: self._color_attr("rgb_color"))
    rgbw_color = property(lambda self: self._color_attr("rgbw_color"))
    rgbww_color = property(lambda self: self._color_attr("rgbww_color"))
    xy_color = property(lambda self: self._color_attr("xy_color"))
    color_temp_kelvin = property(lambda self: self._color_attr("color_temp_kelvin"))
    effect = property(lambda self: self._color_attr("effect"))

    @property
    def effect_list(self) -> list[str] | None:
        color = self._color()
        return color.attributes.get("effect_list") if color else None

    @property
    def min_color_temp_kelvin(self) -> int:
        color = self._color()
        return (color.attributes.get("min_color_temp_kelvin") if color else None) or 2000

    @property
    def max_color_temp_kelvin(self) -> int:
        color = self._color()
        return (color.attributes.get("max_color_temp_kelvin") if color else None) or 6500

    # ---- actions --------------------------------------------------------
    def _light_parts(self) -> list[str]:
        c = self.combiner
        parts = [s.entity_id for s in (self._color(), c.state(ROLE_BRIGHTNESS)) if s and s.domain == "light"]
        return list(dict.fromkeys(parts))

    async def async_turn_on(self, **kwargs: Any) -> None:
        c = self.combiner
        lights = self._light_parts()
        if not c.is_on and (c.roles.get(ROLE_POWER_ON)
                            or any(e not in lights for e in c._fallback_switches())):
            # Lights are switched on by the calls below; power parts go first.
            await c.async_power(True)
        color = self._color()
        bright = c.state(ROLE_BRIGHTNESS)
        color_data = {k: kwargs[k] for k in _COLOR_KEYS + _PASS_KEYS if k in kwargs}
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        if bright is not None and bright.domain != "light":
            if brightness is not None:
                low, high = float(bright.attributes.get("min", 0)), float(bright.attributes.get("max", 100))
                step = float(bright.attributes.get("step", 1) or 1)
                value = round(round((low + brightness / 255 * (high - low)) / step) * step, 6)
                await c.async_call(bright.entity_id, "set_value", {"value": value})
            brightness = None
        elif bright is not None and (color is None or bright.entity_id != color.entity_id):
            # A separate light for brightness only.
            data = {k: kwargs[k] for k in _PASS_KEYS if k in kwargs}
            if brightness is not None:
                data[ATTR_BRIGHTNESS] = brightness
            await c.async_call(bright.entity_id, "turn_on", data)
            brightness = None
        if color is not None:
            if brightness is not None:
                color_data[ATTR_BRIGHTNESS] = brightness
            await c.async_call(color.entity_id, "turn_on", color_data)

    async def async_turn_off(self, **kwargs: Any) -> None:
        c = self.combiner
        if c.roles.get(ROLE_POWER_OFF):
            await c.async_power(False)
            return
        lights = self._light_parts()
        for entity_id in lights:
            await c.async_call(entity_id, "turn_off")
        others = [e for e in c._fallback_switches() if e not in lights]
        if others or not lights:
            await c.async_power(False)
