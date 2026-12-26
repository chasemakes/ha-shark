#!/usr/bin/env python3
"""Look at a vacuum from the command line. This never moves it.

uv run --with aiomqtt==2.5.1 tools/shark.py status 192.168.1.50
uv run --with aiomqtt==2.5.1 tools/shark.py rooms 192.168.1.50
uv run --with aiomqtt==2.5.1 tools/shark.py watch 192.168.1.50
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "custom_components/shark_local"))

from protocol import SavedMap, SharkClient, SharkError, State, Status


def _describe(status: Status) -> str:
    try:
        state = State(status.state).name.replace("_", " ").capitalize()
    except ValueError:
        state = f"Unknown state {status.state}"
    text = f"{state}, battery {status.battery}%"
    if status.errors:
        text += f", errors {list(status.errors)}"
    if status.warnings:
        text += f", warnings {list(status.warnings)}"
    return text


async def _watch(host: str) -> None:
    last: Status | None = None

    def on_status(status: Status) -> None:
        nonlocal last
        if status != last:
            last = status
            print(f"{datetime.now():%H:%M:%S}  {_describe(status)}", flush=True)

    def on_map(saved: SavedMap) -> None:
        print(f"{datetime.now():%H:%M:%S}  Saved map: {', '.join(saved.rooms)}")

    async with SharkClient(host, on_status=on_status, on_map=on_map) as client:
        await client.get_status()
        await asyncio.Event().wait()


async def _main(action: str, host: str) -> None:
    if action == "watch":
        await _watch(host)
        return
    async with SharkClient(host) as client:
        if action == "status":
            print(_describe(await client.get_status()))
        else:
            print("\n".join((await client.get_map()).rooms))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Look at a Shark vacuum.")
    parser.add_argument("action", choices=["status", "rooms", "watch"])
    parser.add_argument("host", help="the vacuum's IP address")
    args = parser.parse_args()
    try:
        asyncio.run(_main(args.action, args.host))
    except SharkError as err:
        sys.exit(f"Error: {err}")
    except KeyboardInterrupt:
        pass
