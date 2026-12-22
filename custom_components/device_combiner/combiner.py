"""One combined device: which part plays which role, and when it changes."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event

from .const import (
    CONF_EXTRAS,
    CONF_KIND,
    CONF_MEDIA_SOURCES,
    CONF_POWER_ON_WAIT,
    DEFAULT_POWER_ON_WAIT,
    EACH_IN_ORDER,
    KIND_ROLES,
    KINDS_WITH_WAIT,
    MISSING,
    OFF_STATES,
    ROLE_CLOSE,
    ROLE_DOMAINS,
    ROLE_MEDIA,
    ROLE_OPEN,
    ROLE_OPEN_STATE,
    ROLE_OSCILLATE,
    ROLE_POWER_OFF,
    ROLE_POWER_ON,
    ROLE_POWER_STATE,
    ROLE_SOURCE,
    ROLE_STOP,
)

_PLAYING_STATES = {"playing", "paused", "buffering"}

_LOGGER = logging.getLogger(__name__)

# The action that switches each kind of part on or off.
_ON = {"button": ("button", "press"), "input_button": ("input_button", "press"),
       "script": ("script", "turn_on"), "scene": ("scene", "turn_on")}
_OFF_CAPABLE = {"switch", "light", "input_boolean", "media_player", "remote", "fan", "climate", "script"}
# Open, close and stop: what a cover part does; any other part is pressed or switched on.
# Roles whose switch says nothing about whether the device is on.
_NOT_POWER = {ROLE_OSCILLATE, ROLE_OPEN_STATE}
_COVER_ACTION = {ROLE_OPEN: "open_cover", ROLE_CLOSE: "close_cover", ROLE_STOP: "stop_cover"}


def as_list(value) -> list[str]:
    if not value:
        return []
    return [value] if isinstance(value, str) else [v for v in value if v]


# ---- numbers as fractions --------------------------------------------------
# A number part (volume, brightness, speed, position) is read and set as 0..1 of
# its own range, rounded to its step. A sensor has no range: it reads as 0..100.
def number_range(state: State) -> tuple[float, float, float]:
    if state.domain == "sensor":
        return 0.0, 100.0, 1.0
    low, high = float(state.attributes.get("min", 0)), float(state.attributes.get("max", 100))
    return low, high, float(state.attributes.get("step", 1) or 1)


def fraction(state: State | None) -> float | None:
    """A number part's value as 0..1, or None when it can't be read."""
    if state is None:
        return None
    try:
        low, high, _step = number_range(state)
        return max(0.0, min(1.0, (float(state.state) - low) / (high - low))) if high > low else None
    except ValueError:
        return None


def number_value(state: State, part: float) -> float:
    """The number part's value for 0..1, on its step."""
    low, high, step = number_range(state)
    value = low + max(0.0, min(1.0, part)) * (high - low)
    return round(round(value / step) * step, 6)


def number_step(state: State, direction: int) -> float:
    """One step up (1) or down (-1) from the number part's value, within its range."""
    low, high, step = number_range(state)
    return max(low, min(high, float(state.state) + direction * step))


class Combiner:
    """Holds the configuration and answers "which entity does this now?"."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        # Configure saves the whole setup, so a role cleared there stays cleared.
        self.config = {**(entry.options or entry.data), CONF_KIND: entry.data[CONF_KIND]}
        self.kind: str = self.config[CONF_KIND]
        self.roles: dict[str, list[str]] = {
            role: as_list(self.config.get(role)) for role in KIND_ROLES[self.kind]
        }
        self.extras: list[str] = as_list(self.config.get(CONF_EXTRAS))
        sources = self.config.get(CONF_MEDIA_SOURCES) or []
        if isinstance(sources, str):
            sources = sources.split(",")
        self.media_sources: list[str] = [s.strip() for s in sources if str(s).strip()]
        self.power_on_wait = float(self.config.get(CONF_POWER_ON_WAIT, DEFAULT_POWER_ON_WAIT) or 0) \
            if self.kind in KINDS_WITH_WAIT else 0.0
        self._listeners: set[Callable[[], None]] = set()
        self._changed = asyncio.Event()

    # ---- parts ---------------------------------------------------------
    @property
    def parts(self) -> list[str]:
        """Every entity this device is made of, roles first, without repeats."""
        seen: dict[str, None] = {}
        for entities in self.roles.values():
            seen.update(dict.fromkeys(entities))
        seen.update(dict.fromkeys(self.extras))
        return list(seen)

    def usable(self, entity_id: str) -> State | None:
        state = self.hass.states.get(entity_id)
        return state if state is not None and state.state not in MISSING else None

    def pick(self, role: str) -> str | None:
        """The first available entity for a role; later ones are fallbacks."""
        usable = [e for e in self.roles.get(role, []) if self.usable(e)]
        if role == ROLE_MEDIA and len(usable) > 1:
            # One device can have several players (Cast is "off" while nothing is cast, while the
            # Android TV one is on): the one playing wins, then one that's on.
            for wanted in (_PLAYING_STATES, None):
                for entity_id in usable:
                    state = self.hass.states.get(entity_id).state
                    if state in wanted if wanted else state not in OFF_STATES:
                        return entity_id
        return usable[0] if usable else None

    def state(self, role: str) -> State | None:
        entity_id = self.pick(role)
        return self.hass.states.get(entity_id) if entity_id else None

    def active_parts(self) -> dict[str, str]:
        """Which entity does what right now, for the attributes."""
        active = {}
        for role, entities in self.roles.items():
            if role in EACH_IN_ORDER:
                if entities:
                    active[role] = ", ".join(entities)
            elif (entity_id := self.pick(role)):
                active[role] = entity_id
        return active

    # ---- power ---------------------------------------------------------
    def _state_parts(self) -> list[str]:
        """What tells whether it is on: the state role, else the parts that do the work.

        Only parts that report on or off count (a brightness number at 0 is not
        "on"). With none of those, the on parts themselves, such as a plug.
        """
        if self.roles.get(ROLE_POWER_STATE):
            return self.roles[ROLE_POWER_STATE]
        reports = set(ROLE_DOMAINS[ROLE_POWER_STATE])
        working = [e for role, ents in self.roles.items() if role not in EACH_IN_ORDER | _NOT_POWER
                   for e in ents if e.split(".", 1)[0] in reports]
        return working or [e for e in self.roles.get(ROLE_POWER_ON, []) if e.split(".", 1)[0] in reports]

    @property
    def available(self) -> bool:
        """Available while any part can be read, or while something can turn it on.

        A TV that drops off the network when it is off then shows as off, not
        unavailable, so it can still be switched on (for example by Wake-on-LAN).
        """
        return any(self.usable(e) for e in self.parts) or any(
            self.roles.get(role) for role in (ROLE_POWER_ON, ROLE_OPEN, ROLE_CLOSE))

    @property
    def is_on(self) -> bool:
        if self.roles.get(ROLE_POWER_STATE):
            # The state role: the first readable one decides.
            state = self.state(ROLE_POWER_STATE)
            return bool(state) and state.state not in OFF_STATES
        return any((s := self.usable(e)) is not None and s.state not in OFF_STATES for e in self._state_parts())

    def media_active(self) -> str | None:
        """The media role's player, while the current input is one it serves."""
        player = self.pick(ROLE_MEDIA)
        if not player:
            return None
        if self.media_sources:
            source = self.current_source()
            if source not in self.media_sources:
                return None
        return player

    def current_source(self) -> str | None:
        state = self.state(ROLE_SOURCE)
        if state is None:
            return None
        if state.domain == "media_player":
            return state.attributes.get("source")
        return state.state

    async def async_call(self, entity_id: str, service: str, data: dict | None = None) -> None:
        domain = entity_id.split(".", 1)[0]
        await self.hass.services.async_call(domain, service, {"entity_id": entity_id, **(data or {})},
                                            blocking=True)

    async def _switch_part(self, entity_id: str, on: bool) -> None:
        domain = entity_id.split(".", 1)[0]
        if on:
            target_domain, service = _ON.get(domain, (domain, "turn_on"))
        elif domain in _OFF_CAPABLE:
            target_domain, service = domain, "turn_off"
        else:
            # A button or scene has no "off"; listing one there presses it.
            target_domain, service = _ON[domain]
        await self.hass.services.async_call(target_domain, service, {"entity_id": entity_id}, blocking=True)

    def _fallback_switches(self) -> list[str]:
        """Without on/off parts, switch the part that reports the state (or does the work)."""
        for entity_id in self._state_parts():
            if entity_id.split(".", 1)[0] in _OFF_CAPABLE and self.hass.states.get(entity_id) is not None:
                return [entity_id]
        return []

    async def _each(self, parts: list[str], what: str, act) -> None:
        """Run act on every part in order; one failing does not stop the rest."""
        if not parts:
            raise HomeAssistantError(f"{self.entry.title}: nothing set up to {what}")
        errors = []
        for entity_id in parts:
            try:
                await act(entity_id)
            except HomeAssistantError as err:
                _LOGGER.warning("%s: %s failed (%s)", self.entry.title, entity_id, err)
                errors.append(err)
        if len(errors) == len(parts):
            raise HomeAssistantError(f"{self.entry.title}: could not {what}")

    async def async_power(self, on: bool) -> None:
        """Switch every on (or off) part in order, then wait for it to answer."""
        parts = self.roles.get(ROLE_POWER_ON if on else ROLE_POWER_OFF) or self._fallback_switches()
        await self._each(parts, f"turn it {'on' if on else 'off'}", lambda e: self._switch_part(e, on))
        if on:
            await self.async_wait_until_on()

    async def async_run(self, role: str) -> None:
        """Open, close or stop: a cover part does that; buttons, scripts and switches are pressed."""
        async def act(entity_id: str) -> None:
            if entity_id.startswith("cover."):
                await self.async_call(entity_id, _COVER_ACTION[role])
            else:
                await self._switch_part(entity_id, True)
        await self._each(self.roles.get(role, []), role, act)

    async def async_wait_until_on(self) -> bool:
        """After switching on, wait until it reports on, so a next step (an input) reaches it."""
        if self.is_on or not self.power_on_wait or not self._state_parts():
            # Nothing can say it's on: don't wait for an answer that never comes.
            return self.is_on
        loop = self.hass.loop
        deadline = loop.time() + self.power_on_wait
        while not self.is_on:
            remaining = deadline - loop.time()
            if remaining <= 0:
                return False
            self._changed.clear()
            try:
                await asyncio.wait_for(self._changed.wait(), remaining)
            except TimeoutError:
                return self.is_on
        return True

    # ---- updates -------------------------------------------------------
    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.add(listener)
        return lambda: self._listeners.discard(listener)

    @callback
    def _part_changed(self, _event: Event) -> None:
        self._changed.set()
        for listener in list(self._listeners):
            listener()

    def async_start(self) -> None:
        if self.parts:
            self.entry.async_on_unload(
                async_track_state_change_event(self.hass, self.parts, self._part_changed))

