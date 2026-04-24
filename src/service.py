from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from .models import EventIn
from .store import DedupStore

logger = logging.getLogger("aggregator")


class AggregatorService:
    def __init__(self, store: DedupStore) -> None:
        self.store = store
        self.queue: asyncio.Queue[EventIn] = asyncio.Queue()
        self.received = 0
        self.duplicate_dropped = 0
        self.started_at = datetime.now(timezone.utc)
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()

    async def start(self) -> None:
        self._stop_event.clear()
        self._task = asyncio.create_task(self._consumer_loop())

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            await self.queue.put(
                EventIn(
                    topic="__shutdown__",
                    event_id="__shutdown__",
                    timestamp=datetime.now(timezone.utc),
                    source="system",
                    payload={},
                )
            )
            await self._task
        self.store.close()

    async def publish(self, events: list[EventIn]) -> None:
        self.received += len(events)
        for event in events:
            await self.queue.put(event)

    async def wait_until_drained(self) -> None:
        await self.queue.join()

    async def _consumer_loop(self) -> None:
        while not self._stop_event.is_set():
            event = await self.queue.get()
            try:
                if event.topic == "__shutdown__" and event.event_id == "__shutdown__":
                    continue
                is_new = self.store.insert_if_new(event)
                if is_new:
                    logger.info(
                        "processed event topic=%s event_id=%s",
                        event.topic,
                        event.event_id,
                    )
                else:
                    self.duplicate_dropped += 1
                    logger.info(
                        "duplicate dropped topic=%s event_id=%s",
                        event.topic,
                        event.event_id,
                    )
            finally:
                self.queue.task_done()

    def uptime_seconds(self) -> float:
        return (datetime.now(timezone.utc) - self.started_at).total_seconds()
