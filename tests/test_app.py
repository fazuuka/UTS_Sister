from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from src.app import create_app


def make_event(event_id: str, topic: str = "app.logs") -> dict:
    return {
        "topic": topic,
        "event_id": event_id,
        "timestamp": "2026-04-24T10:00:00+00:00",
        "source": "unit-test",
        "payload": {"value": 1},
    }


def build_client(db_path: Path) -> TestClient:
    app = create_app(str(db_path))
    return TestClient(app)


def test_publish_single_event_and_fetch(tmp_path: Path) -> None:
    db_path = tmp_path / "dedup.db"
    with build_client(db_path) as client:
        resp = client.post("/publish", json=make_event("evt-1"))
        assert resp.status_code == 200

        events_resp = client.get("/events", params={"topic": "app.logs"})
        assert events_resp.status_code == 200
        events = events_resp.json()["events"]
        assert len(events) == 1
        assert events[0]["event_id"] == "evt-1"


def test_dedup_drops_duplicate_event(tmp_path: Path) -> None:
    db_path = tmp_path / "dedup.db"
    with build_client(db_path) as client:
        client.post("/publish", json=make_event("evt-dup"))
        client.post("/publish", json=make_event("evt-dup"))

        stats = client.get("/stats").json()
        assert stats["received"] == 2
        assert stats["unique_processed"] == 1
        assert stats["duplicate_dropped"] == 1


def test_batch_publish_with_duplicates(tmp_path: Path) -> None:
    db_path = tmp_path / "dedup.db"
    payload = [
        make_event("evt-1"),
        make_event("evt-2"),
        make_event("evt-2"),
        make_event("evt-3"),
    ]
    with build_client(db_path) as client:
        resp = client.post("/publish", json=payload)
        assert resp.status_code == 200
        assert resp.json()["received"] == 4

        stats = client.get("/stats").json()
        assert stats["unique_processed"] == 3
        assert stats["duplicate_dropped"] == 1


def test_schema_validation_missing_topic(tmp_path: Path) -> None:
    db_path = tmp_path / "dedup.db"
    bad_event = make_event("evt-invalid")
    bad_event.pop("topic")

    with build_client(db_path) as client:
        resp = client.post("/publish", json=bad_event)
        assert resp.status_code == 422


def test_schema_validation_bad_timestamp(tmp_path: Path) -> None:
    db_path = tmp_path / "dedup.db"
    bad_event = make_event("evt-invalid-ts")
    bad_event["timestamp"] = "not-iso8601"

    with build_client(db_path) as client:
        resp = client.post("/publish", json=bad_event)
        assert resp.status_code == 422


def test_persistence_after_restart(tmp_path: Path) -> None:
    db_path = tmp_path / "dedup.db"

    with build_client(db_path) as client1:
        client1.post("/publish", json=make_event("evt-persist"))

    with build_client(db_path) as client2:
        client2.post("/publish", json=make_event("evt-persist"))
        events = client2.get("/events", params={"topic": "app.logs"}).json()["events"]
        assert len(events) == 1


def test_stats_topics_consistent(tmp_path: Path) -> None:
    db_path = tmp_path / "dedup.db"
    with build_client(db_path) as client:
        client.post("/publish", json=make_event("evt-a", topic="service.a"))
        client.post("/publish", json=make_event("evt-b", topic="service.b"))

        stats = client.get("/stats").json()
        assert sorted(stats["topics"]) == ["service.a", "service.b"]
        assert stats["unique_processed"] == 2


def test_small_stress_batch_runtime(tmp_path: Path) -> None:
    db_path = tmp_path / "dedup.db"
    total = 600
    duplicate_pool = 120
    payload = []
    for i in range(total):
        if i < duplicate_pool * 2:
            event_id = f"dup-{i % duplicate_pool}"
        else:
            event_id = f"uniq-{i}"
        payload.append(make_event(event_id, topic="stress.topic"))

    with build_client(db_path) as client:
        start = time.perf_counter()
        resp = client.post("/publish", json=payload)
        elapsed = time.perf_counter() - start

        assert resp.status_code == 200
        assert elapsed < 5.0

        stats = client.get("/stats").json()
        assert stats["received"] == total
        assert stats["duplicate_dropped"] >= duplicate_pool
