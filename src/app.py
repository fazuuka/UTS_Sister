from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Body, FastAPI, Query

from .models import EventIn, PublishResponse, StatsResponse
from .service import AggregatorService
from .store import DedupStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


def create_app(db_path: str | None = None) -> FastAPI:
    resolved_db_path = db_path or os.getenv("DEDUP_DB_PATH", "./data/dedup.db")
    store = DedupStore(resolved_db_path)
    service = AggregatorService(store)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await service.start()
        app.state.service = service
        yield
        await service.stop()

    app = FastAPI(title="Pub-Sub Log Aggregator", version="1.0.0", lifespan=lifespan)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/publish", response_model=PublishResponse)
    async def publish(
        payload: Annotated[EventIn | list[EventIn], Body(...)],
        sync: bool = Query(True, description="Wait until queue is drained before returning"),
    ) -> PublishResponse:
        events = payload if isinstance(payload, list) else [payload]
        await service.publish(events)
        if sync:
            await service.wait_until_drained()
        return PublishResponse(received=len(events), enqueued=len(events))

    @app.get("/events")
    async def get_events(topic: str | None = Query(default=None)) -> dict[str, list[dict]]:
        events = store.get_events(topic=topic)
        return {"events": events}

    @app.get("/stats", response_model=StatsResponse)
    async def get_stats() -> StatsResponse:
        return StatsResponse(
            received=service.received,
            unique_processed=store.get_unique_count(),
            duplicate_dropped=service.duplicate_dropped,
            topics=store.get_topics(),
            uptime_seconds=round(service.uptime_seconds(), 3),
        )

    return app
