"""The combined media player: power, input, volume and media each from the part that does it best."""
from __future__ import annotations

from typing import Any

from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerState,
)
from homeassistant.components.media_player import (
    MediaPlayerEntityFeature as F,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .combiner import Combiner
from .const import ROLE_POWER_OFF, ROLE_POWER_ON, ROLE_SOURCE, ROLE_VOLUME
from .entity import MainEntity

# Features that come from whichever player is showing media.
_MEDIA_FEATURES = (F.PAUSE | F.PLAY | F.STOP | F.NEXT_TRACK | F.PREVIOUS_TRACK | F.SEEK | F.PLAY_MEDIA
                   | F.SHUFFLE_SET | F.REPEAT_SET | F.MEDIA_ENQUEUE | F.MEDIA_ANNOUNCE | F.CLEAR_PLAYLIST)
_PLAYING = {"playing": MediaPlayerState.PLAYING, "paused": MediaPlayerState.PAUSED,
            "buffering": MediaPlayerState.BUFFERING}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([CombinedMediaPlayer(entry.runtime_data)])


def _features(state: State | None) -> F:
    return F(int(state.attributes.get("supported_features", 0))) if state else F(0)


class CombinedMediaPlayer(MainEntity, MediaPlayerEntity, RestoreEntity):
    def __init__(self, combiner: Combiner) -> None:
        super().__init__(combiner)
        # A TV that is off lists no inputs; keep the last list so one can be picked to turn it on.
        self._last_sources: list[str] | None = None

    async def async_added_to_hass(self) -> None:
        last = await self.async_get_last_state()
        if last is not None and last.attributes.get("source_list"):
            self._last_sources = list(last.attributes["source_list"])
        await super().async_added_to_hass()

    # ---- which part -----------------------------------------------------
    def _media(self) -> State | None:
        """The player whose media is shown: the media part on its inputs, else the input part."""
        c = self.combiner
        if not c.is_on:
            return None
        entity_id = c.media_active()
        if entity_id:
            return c.hass.states.get(entity_id)
        state = c.state(ROLE_SOURCE)
        return state if state is not None and state.domain == "media_player" else None

    def _volume(self) -> State | None:
        return self.combiner.state(ROLE_VOLUME)

    def _sound(self) -> State | None:
        """Sound mode from the volume part if it has one, else from the input part."""
        for state in (self._volume(), self.combiner.state(ROLE_SOURCE)):
            if state is not None and state.domain == "media_player" and state.attributes.get("sound_mode_list"):
                return state
        return None

    # ---- state ----------------------------------------------------------
    @property
    def state(self) -> MediaPlayerState:
        if not self.combiner.is_on:
            return MediaPlayerState.OFF
        media = self._media()
        if media is not None and media.state in _PLAYING:
            return _PLAYING[media.state]
        return MediaPlayerState.ON

    @property
    def supported_features(self) -> F:
        c = self.combiner
        features = F(0)
        if c.roles.get(ROLE_POWER_ON) or c._fallback_switches():
            features |= F.TURN_ON
        if c.roles.get(ROLE_POWER_OFF) or c._fallback_switches():
            features |= F.TURN_OFF
        volume = self._volume()
        if volume is not None:
            if volume.domain == "media_player":
                features |= _features(volume) & (F.VOLUME_SET | F.VOLUME_MUTE | F.VOLUME_STEP)
            else:
                features |= F.VOLUME_SET | F.VOLUME_STEP
        source = c.state(ROLE_SOURCE)
        if self._last_sources or (
                source is not None and (source.domain != "media_player" or _features(source) & F.SELECT_SOURCE)):
            features |= F.SELECT_SOURCE
        if self._sound() is not None:
            features |= F.SELECT_SOUND_MODE
        features |= _features(self._media()) & _MEDIA_FEATURES
        return features

    # volume
    @property
    def volume_level(self) -> float | None:
        state = self._volume()
        if state is None:
            return None
        if state.domain == "media_player":
            return state.attributes.get("volume_level")
        try:
            low, high = float(state.attributes.get("min", 0)), float(state.attributes.get("max", 100))
            return max(0.0, min(1.0, (float(state.state) - low) / (high - low))) if high > low else None
        except ValueError:
            return None

    @property
    def is_volume_muted(self) -> bool | None:
        state = self._volume()
        return state.attributes.get("is_volume_muted") if state is not None else None

    # input
    @property
    def source(self) -> str | None:
        return self.combiner.current_source()

    @property
    def source_list(self) -> list[str] | None:
        state = self.combiner.state(ROLE_SOURCE)
        sources = None
        if state is not None:
            sources = state.attributes.get("source_list" if state.domain == "media_player" else "options")
        if sources:
            self._last_sources = list(sources)
        return self._last_sources

    @property
    def sound_mode(self) -> str | None:
        state = self._sound()
        return state.attributes.get("sound_mode") if state else None

    @property
    def sound_mode_list(self) -> list[str] | None:
        state = self._sound()
        return state.attributes.get("sound_mode_list") if state else None

    # media
    def _media_attr(self, key: str) -> Any:
        media = self._media()
        return media.attributes.get(key) if media is not None else None

    media_content_id = property(lambda self: self._media_attr("media_content_id"))
    media_content_type = property(lambda self: self._media_attr("media_content_type"))
    media_duration = property(lambda self: self._media_attr("media_duration"))
    media_position = property(lambda self: self._media_attr("media_position"))
    media_position_updated_at = property(lambda self: self._media_attr("media_position_updated_at"))
    media_title = property(lambda self: self._media_attr("media_title"))
    media_artist = property(lambda self: self._media_attr("media_artist"))
    media_album_name = property(lambda self: self._media_attr("media_album_name"))
    media_album_artist = property(lambda self: self._media_attr("media_album_artist"))
    media_series_title = property(lambda self: self._media_attr("media_series_title"))
    media_season = property(lambda self: self._media_attr("media_season"))
    media_episode = property(lambda self: self._media_attr("media_episode"))
    app_name = property(lambda self: self._media_attr("app_name"))
    shuffle = property(lambda self: self._media_attr("shuffle"))
    repeat = property(lambda self: self._media_attr("repeat"))

    @property
    def entity_picture(self) -> str | None:
        # The playing part's own picture link already works in the frontend.
        return self._media_attr("entity_picture")

    # ---- actions --------------------------------------------------------
    async def async_turn_on(self) -> None:
        await self.combiner.async_power(True)

    async def async_turn_off(self) -> None:
        await self.combiner.async_power(False)

    async def _volume_call(self, service: str, number_value: float | None = None, **data) -> None:
        state = self._volume()
        if state is None:
            return
        if state.domain == "media_player":
            await self.combiner.async_call(state.entity_id, service, data)
        elif number_value is not None:
            await self.combiner.async_call(state.entity_id, "set_value", {"value": number_value})

    def _number_value(self, level: float) -> float | None:
        state = self._volume()
        if state is None or state.domain == "media_player":
            return None
        low, high = float(state.attributes.get("min", 0)), float(state.attributes.get("max", 100))
        step = float(state.attributes.get("step", 1) or 1)
        value = low + max(0.0, min(1.0, level)) * (high - low)
        return round(round(value / step) * step, 6)

    async def async_set_volume_level(self, volume: float) -> None:
        await self._volume_call("volume_set", self._number_value(volume), volume_level=volume)

    async def async_volume_up(self) -> None:
        state = self._volume()
        if state is not None and state.domain != "media_player":
            step = float(state.attributes.get("step", 1) or 1)
            await self.combiner.async_call(state.entity_id, "set_value", {
                "value": min(float(state.attributes.get("max", 100)), float(state.state) + step)})
        else:
            await self._volume_call("volume_up")

    async def async_volume_down(self) -> None:
        state = self._volume()
        if state is not None and state.domain != "media_player":
            step = float(state.attributes.get("step", 1) or 1)
            await self.combiner.async_call(state.entity_id, "set_value", {
                "value": max(float(state.attributes.get("min", 0)), float(state.state) - step)})
        else:
            await self._volume_call("volume_down")

    async def async_mute_volume(self, mute: bool) -> None:
        await self._volume_call("volume_mute", is_volume_muted=mute)

    async def async_select_source(self, source: str) -> None:
        c = self.combiner
        if not c.is_on and (c.roles.get(ROLE_POWER_ON) or c._fallback_switches()):
            # An input picked while it is off turns it on first.
            await c.async_power(True)
        state = c.state(ROLE_SOURCE)
        if state is None:
            return
        if state.domain == "media_player":
            await c.async_call(state.entity_id, "select_source", {"source": source})
        else:
            await c.async_call(state.entity_id, "select_option", {"option": source})

    async def async_select_sound_mode(self, sound_mode: str) -> None:
        state = self._sound()
        if state is not None:
            await self.combiner.async_call(state.entity_id, "select_sound_mode", {"sound_mode": sound_mode})

    async def _media_call(self, service: str, **data) -> None:
        media = self._media()
        if media is not None:
            await self.combiner.async_call(media.entity_id, service, data)

    async def async_media_play(self) -> None:
        await self._media_call("media_play")

    async def async_media_pause(self) -> None:
        await self._media_call("media_pause")

    async def async_media_stop(self) -> None:
        await self._media_call("media_stop")

    async def async_media_next_track(self) -> None:
        await self._media_call("media_next_track")

    async def async_media_previous_track(self) -> None:
        await self._media_call("media_previous_track")

    async def async_media_seek(self, position: float) -> None:
        await self._media_call("media_seek", seek_position=position)

    async def async_set_shuffle(self, shuffle: bool) -> None:
        await self._media_call("shuffle_set", shuffle=shuffle)

    async def async_set_repeat(self, repeat) -> None:
        await self._media_call("repeat_set", repeat=repeat)

    async def async_clear_playlist(self) -> None:
        await self._media_call("clear_playlist")

    async def async_play_media(self, media_type, media_id, **kwargs) -> None:
        await self._media_call("play_media", media_content_type=media_type, media_content_id=media_id,
                               **{k: v for k, v in kwargs.items() if k in ("enqueue", "announce", "extra")})
