import asyncio
import json
import logging
from collections.abc import AsyncIterator

log = logging.getLogger(__name__)


class AuctionEvents:
    """Single-process invalidation signals. Subscribers fetch the latest snapshot."""

    def __init__(self) -> None:
        self.loop = asyncio.get_running_loop()
        self.subscribers: dict[str, set[asyncio.Event]] = {}

    def notify(self, auction_id: str) -> None:
        try:
            self.loop.call_soon_threadsafe(self._signal, auction_id)
        except RuntimeError:
            log.exception("Could not schedule refresh for auction %s", auction_id)

    def _signal(self, auction_id: str) -> None:
        for ready in self.subscribers.get(auction_id, ()):
            ready.set()

    def notify_all(self) -> None:
        try:
            self.loop.call_soon_threadsafe(self._signal_all)
        except RuntimeError:
            log.exception("Could not schedule refresh for all auctions")

    def _signal_all(self) -> None:
        for listeners in self.subscribers.values():
            for ready in listeners:
                ready.set()

    async def subscribe(self, auction_id: str) -> AsyncIterator[str]:
        ready = asyncio.Event()
        listeners = self.subscribers.setdefault(auction_id, set())
        listeners.add(ready)
        data = json.dumps({"auction_id": auction_id})
        try:
            yield ": connected\n\n"
            while True:
                try:
                    async with asyncio.timeout(15):
                        await ready.wait()
                except TimeoutError:
                    yield ": keepalive\n\n"
                else:
                    ready.clear()
                    yield f"event: auction_changed\ndata: {data}\n\n"
        finally:
            listeners.remove(ready)
            if not listeners:
                del self.subscribers[auction_id]
