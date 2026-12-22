"""The combined cover: open, close and stop with some parts, position and state from others.

For example curtains on an IR remote: buttons or scripts to open, close and stop,
and a contact sensor that says whether they're open.
"""
from __future__ import annotations

from typing import Any

from homeassistant.components.cover import (
    ATTR_POSITION,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .combiner import Combiner, fraction, number_value
from .const import ROLE_CLOSE, ROLE_OPEN, ROLE_OPEN_STATE, ROLE_POSITION, ROLE_STOP
from .entity import MainEntity

_F = CoverEntityFeature


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([CombinedCover(entry.runtime_data)])


def _cover_features(state: State | None) -> CoverEntityFeature:
    if state is None or state.domain != "cover":
        return _F(0)
    return _F(int(state.attributes.get("supported_features", 0)))


class CombinedCover(MainEntity, CoverEntity):
    def __init__(self, combiner: Combiner) -> None:
        super().__init__(combiner)

    def _position(self) -> State | None:
        return self.combiner.state(ROLE_POSITION)

    def _open_state(self) -> State | None:
        return self.combiner.state(ROLE_OPEN_STATE)

    def _settable(self) -> State | None:
        """The position part, when it can be set (a sensor only reads)."""
        state = self._position()
        if state is None or state.domain == "sensor":
            return None
        if state.domain == "cover" and not _cover_features(state) & _F.SET_POSITION:
            return None
        return state

    def _covers(self) -> list[State]:
        return [s for s in (self._open_state(), self._position()) if s is not None and s.domain == "cover"]

    # ---- state ----------------------------------------------------------
    @property
    def current_cover_position(self) -> int | None:
        state = self._position()
        if state is None:
            return None
        if state.domain == "cover":
            value = state.attributes.get("current_position")
            return None if value is None else int(value)
        part = fraction(state)
        return None if part is None else round(100 * part)

    @property
    def is_closed(self) -> bool | None:
        state = self._open_state()
        if state is not None:
            return state.state == "closed" if state.domain == "cover" else state.state == "off"
        position = self.current_cover_position
        return None if position is None else position == 0

    @property
    def is_opening(self) -> bool:
        return any(s.state == "opening" for s in self._covers())

    @property
    def is_closing(self) -> bool:
        return any(s.state == "closing" for s in self._covers())

    @property
    def assumed_state(self) -> bool:
        # Nothing reports where it is: keep both open and close usable.
        return self.is_closed is None

    @property
    def supported_features(self) -> CoverEntityFeature:
        c = self.combiner
        features = _F(0)
        covers = _cover_features(self._position()) | _cover_features(self._open_state())
        settable = self._settable()
        if c.roles.get(ROLE_OPEN) or covers & _F.OPEN or (settable is not None and settable.domain != "cover"):
            features |= _F.OPEN
        if c.roles.get(ROLE_CLOSE) or covers & _F.CLOSE or (settable is not None and settable.domain != "cover"):
            features |= _F.CLOSE
        if c.roles.get(ROLE_STOP) or covers & _F.STOP:
            features |= _F.STOP
        if settable is not None:
            features |= _F.SET_POSITION
        return features

    # ---- actions --------------------------------------------------------
    def _cover_with(self, feature: CoverEntityFeature) -> State | None:
        return next((s for s in self._covers() if _cover_features(s) & feature), None)

    async def _move(self, role: str, feature: CoverEntityFeature, service: str, end: float) -> None:
        c = self.combiner
        if c.roles.get(role):
            await c.async_run(role)
        elif (cover := self._cover_with(feature)) is not None:
            await c.async_call(cover.entity_id, service)
        elif (settable := self._settable()) is not None and settable.domain != "cover":
            await c.async_call(settable.entity_id, "set_value", {"value": number_value(settable, end)})

    async def async_open_cover(self, **kwargs: Any) -> None:
        await self._move(ROLE_OPEN, _F.OPEN, "open_cover", 1.0)

    async def async_close_cover(self, **kwargs: Any) -> None:
        await self._move(ROLE_CLOSE, _F.CLOSE, "close_cover", 0.0)

    async def async_stop_cover(self, **kwargs: Any) -> None:
        c = self.combiner
        if c.roles.get(ROLE_STOP):
            await c.async_run(ROLE_STOP)
        elif (cover := self._cover_with(_F.STOP)) is not None:
            await c.async_call(cover.entity_id, "stop_cover")

    async def async_set_cover_position(self, **kwargs: Any) -> None:
        state = self._settable()
        if state is None:
            return
        position = int(kwargs[ATTR_POSITION])
        if state.domain == "cover":
            await self.combiner.async_call(state.entity_id, "set_cover_position", {ATTR_POSITION: position})
        else:
            await self.combiner.async_call(state.entity_id, "set_value", {"value": number_value(state, position / 100)})
