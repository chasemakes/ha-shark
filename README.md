# Shark Local for Home Assistant

Controls Shark robot vacuums directly over your home network. It doesn't use a
Shark account or Shark's cloud.

## What it does

- Start, pause, return to dock, and play a sound to find the vacuum
- Clean specific rooms, using the rooms from the Shark app
- Battery level and charging
- What's wrong, in plain words, such as "Both wheels are stuck" or "Can't find its
  location", which usually means it's on the wrong floor
- Finds vacuums by itself and keeps up when their address changes

There's no stop button because the vacuum can only pause or go back to its dock.

## Does my vacuum work?

It works if the vacuum runs its own MQTT server on port 1883. To check without
moving it:

```sh
uv run --with aiomqtt==2.5.1 tools/shark.py status 192.168.1.50
```

| Model | Status and rooms | Commands |
| --- | --- | --- |
| AV2510A0US | Works | Works, including one-room cleaning |

## Set up

Needs Home Assistant 2026.10 or newer.

1. Copy `custom_components/shark_local` into the `custom_components` folder of
   your Home Assistant configuration, then restart Home Assistant.
2. Go to **Settings > Devices & services**. Add the vacuum if it was discovered,
   or choose **Add integration > Shark Local** and enter its address.
3. To clean by room, open the vacuum's settings in Home Assistant and match its
   rooms to your areas. Then use the **Clean area** action.

If you rename or change rooms in the Shark app, Home Assistant asks you to match
them again.

## Good to know

- Anyone on your home network can control these vacuums. That's how Shark built
  them, with or without this integration.
- A Shark update could change or remove local control.

## Development

```sh
uv run pytest
uv run ruff check
uv run ruff format
```

The message format is described in [docs/PROTOCOL.md](docs/PROTOCOL.md).

## Credits

The message format was worked out by the people behind
[sharklocal](https://github.com/sharkiqlibs/sharklocal), especially in
[pull request 34](https://github.com/sharkiqlibs/sharklocal/pull/34). This is a
separate implementation. It is not affiliated with SharkNinja.
