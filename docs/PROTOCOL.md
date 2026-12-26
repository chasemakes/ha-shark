# How the vacuum talks

The vacuum runs an MQTT server on port 1883 with no password. Messages are
protobuf, encoded as base64. There is no public schema, so fields are known only
by number.

| Topic | Direction |
| --- | --- |
| `/qfeel/PbInput` | To the vacuum |
| `/qfeel/PbOutput` | From the vacuum |

"Checked" means seen on a real AV2510A0US. Everything else comes from
[sharklocal](https://github.com/sharkiqlibs/sharklocal) and its
[pull request 34](https://github.com/sharkiqlibs/sharklocal/pull/34).

## Requests

These only ask for information.

| Request | Fields | Checked |
| --- | --- | --- |
| Status | `8.1 = 3` | Yes |
| Saved map | `39 = 1` | Yes |

## Commands

| Command | Fields | Checked |
| --- | --- | --- |
| Start or resume | `16 = 9` | Yes |
| Pause | `16 = 8` | Yes |
| Return to dock | `16 = 17` | Yes |
| Find the vacuum | `25 = 104` | Yes |
| Choose rooms | `16 = 11`, `39 = 2`, `41 = {1: room name (repeated), 3: map id}` | Yes |

To clean rooms, choose them and then send start.

The Shark app also sends every room's outline (field `6`) when choosing rooms.
We leave it out on purpose: sending an old copy can rename or reshape rooms.

## Status

| Field | Meaning | Checked |
| --- | --- | --- |
| `4` | What it's doing. See `State` in `messages.py` | `4`, `6`, `7`, `13`, `14` |
| `5` | Errors, repeated | No |
| `6` | Warnings, repeated | `29`, picked up. `43`, low light |
| `9.8` | Battery percent | Yes |
| `41` | Finding itself on the saved map: `4` not started, `1` trying, `3` found, `2` failed | `4`, `1`, `3` |

`9.1` looks like a charging flag but is the Wi-Fi state.

A room clean reports state `6`, cleaning, right away, but the vacuum first has to
find itself on its saved map. It can't go to the room until field `41` is `3`,
which took about 20 seconds in testing. If `41` stays at `1`, the vacuum is
probably on the wrong floor for its map.

Warning `43` shows up briefly at the start and end of a clean even when everything
works, so it isn't a sign of a problem by itself.

## Saved map

Sent when asked for, and by itself when the vacuum docks. Around 300 KB.

| Field | Meaning | Checked |
| --- | --- | --- |
| `3 = 1` | Sent by itself after docking | Yes |
| `7.3` | Map id | Yes |
| `7.4` | `4` for the saved map, `1` for the live map during a clean | `4` |
| `7.15` | Rooms, repeated. `.2` is the name and `.4` the outline | Yes |

Spot cleans are stored as rooms named `PinDrop`, which we leave out.

The map also holds the floor plan, walls, doors, dock position and a log.
