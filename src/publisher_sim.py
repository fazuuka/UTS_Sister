from __future__ import annotations

import argparse
import json
import time
import uuid
from datetime import datetime, timezone

import requests


def build_event(topic: str, source: str, event_id: str | None = None) -> dict:
    return {
        "topic": topic,
        "event_id": event_id or str(uuid.uuid4()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "payload": {"message": "demo-event"},
    }


def wait_until_ready(url: str, max_attempts: int = 30, delay_seconds: float = 1.0) -> None:
    health_url = url.rsplit("/", 1)[0] + "/health"
    for attempt in range(1, max_attempts + 1):
        try:
            response = requests.get(health_url, timeout=3)
            if response.status_code == 200:
                print(f"Aggregator ready on attempt {attempt}")
                return
        except requests.RequestException:
            pass
        time.sleep(delay_seconds)
    raise RuntimeError(f"Aggregator not ready after {max_attempts} attempts: {health_url}")


def post_with_retry(url: str, payload: dict | list[dict], max_retries: int = 5) -> dict:
    for attempt in range(max_retries + 1):
        try:
            response = requests.post(url, json=payload, timeout=10)
            response.raise_for_status()
            return response.json()
        except requests.RequestException:
            if attempt == max_retries:
                raise
            time.sleep(0.5 * (2**attempt))

    raise RuntimeError("unreachable")


def main() -> None:
    parser = argparse.ArgumentParser(description="Simple publisher simulator")
    parser.add_argument("--url", default="http://aggregator:8080/publish")
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--duplicate-ratio", type=float, default=0.2)
    parser.add_argument("--topic", default="demo.logs")
    parser.add_argument("--source", default="publisher-sim")
    parser.add_argument("--batch-size", type=int, default=200)
    args = parser.parse_args()

    if args.batch_size < 1:
        raise ValueError("--batch-size must be >= 1")

    wait_until_ready(args.url)

    duplicates = max(1, int(args.count * args.duplicate_ratio))
    duplicate_ids = [str(uuid.uuid4()) for _ in range(duplicates)]

    events: list[dict] = []
    for i in range(args.count):
        event_id = duplicate_ids[i % duplicates] if i < duplicates * 2 else None
        event = build_event(args.topic, args.source, event_id=event_id)
        events.append(event)

    sent = 0
    for start in range(0, len(events), args.batch_size):
        batch = events[start : start + args.batch_size]
        response_payload: dict = post_with_retry(args.url, batch)
        sent += len(batch)
        print(json.dumps(response_payload))
        time.sleep(0.01)

    print(f"Sent {sent} events with duplicate ratio ~= {args.duplicate_ratio}")


if __name__ == "__main__":
    main()
