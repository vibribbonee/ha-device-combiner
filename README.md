# Device Combiner

Makes one Home Assistant device out of the parts of several. A TV that turns on by Wake-on-LAN, plays sound through a soundbar and shows what the streamer plays becomes one media player.

[![Add to Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=vibribbonee&repository=ha-device-combiner&category=integration)

## What you get

- **One control:** a media player, a light or a switch.
- **Each job from the part that does it best.** Per role you pick one or more entities:
  - *Turn on with* and *Turn off with* use each one, in order: Wake-on-LAN, then the TV.
  - The other roles use the first one that's available. The rest are fallbacks: volume from the soundbar, or from the TV when the soundbar is off.
- **Media on the right input.** *Media from* can be limited to inputs, so the streamer's title and play/pause show only while the TV is on its HDMI input.
- **Waits for it to wake.** Picking an input while it's off turns it on first and waits until it answers.
- **Extras.** Sensors, numbers, selects, switches and buttons of other devices, shown on this device too. For example the TV's backlight.
- **Parts hidden** from entity lists while they're part of the device, and shown again when you delete it. Parts you hid yourself stay hidden.
- A TV that drops off the network when it's off shows as off, not unavailable, so it can still be turned on.

### Roles

| Type | Roles |
|---|---|
| Media player | Turn on with, Turn off with, On or off from, Input from, Volume from, Media from |
| Light | Turn on with, Turn off with, On or off from, Brightness from, Color from |
| Switch | Turn on with, Turn off with, On or off from |

Brightness can come from a light or a number; volume from a media player or a number. Without *Turn off with*, the part that says it's on is switched off.

## Setup

1. Install with the button above and restart Home Assistant.
2. **Settings → Devices & services → Add integration → Device Combiner.** Name it, pick the type and the devices it's made of. The next step is filled in from those devices; check it and change what you like.
3. Change it later with **Configure**.

The combined entity's `parts` attribute shows which entity does what right now.

## License

[MIT](LICENSE)
