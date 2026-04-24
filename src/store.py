from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from .models import EventIn


class DedupStore:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._create_tables()

    def _create_tables(self) -> None:
        with self._lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS processed_events (
                    topic TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    source TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    processed_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (topic, event_id)
                )
                """
            )
            self._conn.commit()

    def insert_if_new(self, event: EventIn) -> bool:
        payload_json = json.dumps(event.payload, sort_keys=True, separators=(",", ":"))
        with self._lock:
            cursor = self._conn.execute(
                """
                INSERT OR IGNORE INTO processed_events
                (topic, event_id, timestamp, source, payload_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    event.topic,
                    event.event_id,
                    event.timestamp.isoformat(),
                    event.source,
                    payload_json,
                ),
            )
            self._conn.commit()
            return cursor.rowcount == 1

    def get_events(self, topic: str | None = None) -> list[dict]:
        if topic:
            query = (
                "SELECT topic, event_id, timestamp, source, payload_json, processed_at "
                "FROM processed_events WHERE topic = ? ORDER BY processed_at, event_id"
            )
            args = (topic,)
        else:
            query = (
                "SELECT topic, event_id, timestamp, source, payload_json, processed_at "
                "FROM processed_events ORDER BY processed_at, event_id"
            )
            args = ()

        with self._lock:
            rows = self._conn.execute(query, args).fetchall()

        result: list[dict] = []
        for row in rows:
            result.append(
                {
                    "topic": row["topic"],
                    "event_id": row["event_id"],
                    "timestamp": row["timestamp"],
                    "source": row["source"],
                    "payload": json.loads(row["payload_json"]),
                    "processed_at": row["processed_at"],
                }
            )
        return result

    def get_unique_count(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) AS total FROM processed_events").fetchone()
        return int(row["total"]) if row else 0

    def get_topics(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT DISTINCT topic FROM processed_events ORDER BY topic"
            ).fetchall()
        return [str(row["topic"]) for row in rows]

    def close(self) -> None:
        with self._lock:
            self._conn.close()
