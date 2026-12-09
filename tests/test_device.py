"""Devices: one per connection, reclaimed when its connection ends.

No clock in these assertions: the reader ending is the whole signal, and the fake's `hold` event is
what ends it. A peer that stopped answering is closed by the server's own heartbeat before any of
this runs (aiohttp pings and closes), so its reader ends here like any other — which is why this
file no longer has a deadline to test.
"""

from __future__ import annotations

import asyncio
import threading
import unittest

from reflux.application import App
from tests.fakes import background_loop, run_sync


def counts(**over: int) -> dict[str, int]:
    """The whole stats shape, so a new counter has to show up in these tests too."""
    return {"issued": 0, "reclaimed": 0, "shed": 0, "resync": 0, "refused": 0, **over}


class FakeChannel:
    """A channel as the device table sees it, with a record of what was done to it.

    Subclassed rather than duck-typed so the double stays assignable to what `handle()` takes; it
    skips the base's reader/writer and keeps only what the table touches.
    """

    def __init__(self, *, hold: bool = False) -> None:
        self.hold = threading.Event()
        if not hold:
            self.hold.set()
        self.closed_with: int | None = None
        self.aborted = False
        self.frames: list[str] = []

    def __aiter__(self):
        # `hold` keeps the connection in the table for the duration of a test; released, the
        # reader ends at once and the device is reclaimed, which is the clean-close path.
        return self

    async def __anext__(self) -> str:
        while not self.hold.is_set():
            await asyncio.sleep(0.005)
        raise StopAsyncIteration

    async def send(self, text: str) -> None:
        self.frames.append(text)

    async def close(self, code: int = 1000) -> None:
        self.closed_with = code

    def abort(self) -> None:
        self.aborted = True


def run_connections(app: App, *channels: FakeChannel) -> list[threading.Thread]:
    """Start one `handle()` thread per channel and wait until they are all registered."""
    threads = [
        threading.Thread(target=run_sync, args=(app.handle(channel),), daemon=True)
        for channel in channels
    ]
    for thread in threads:
        thread.start()
    deadline = time.monotonic() + 2.0
    while len(app.devices) < len(channels) and time.monotonic() < deadline:
        time.sleep(0.005)
    return threads


class TestDeviceLifecycle(unittest.TestCase):
    def setUp(self) -> None:
        self.app = App()

    def tearDown(self) -> None:
        self.app.stop()
        for channel in list(self.app.devices):
            channel.hold.set()

    def test_closing_reclaims_the_device(self) -> None:
        channel = FakeChannel()
        run_sync(self.app.handle(channel))  # returns as soon as the connection ends
        self.assertEqual(len(self.app.devices), 0)
        self.assertEqual(self.app.stats, counts(issued=1, reclaimed=1))


if __name__ == "__main__":
    unittest.main()