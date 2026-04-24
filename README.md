# UTS Sistem Pararel dan Terdistribusi

## Tema
Pub-Sub Log Aggregator dengan Idempotent Consumer dan Deduplication.

## Ringkasan Implementasi
Aplikasi ini adalah log aggregator berbasis FastAPI dengan pola publish-subscribe sederhana di dalam satu service process:
- Publisher mengirim event ke endpoint POST /publish.
- Event dimasukkan ke internal queue (asyncio.Queue).
- Subscriber/consumer memproses queue dan melakukan dedup berbasis pasangan (topic, event_id).
- Dedup store menggunakan SQLite (local-only) agar tetap efektif setelah restart container.

## Link YouTube


## Event Model
Format minimal event JSON:

```json
{
  "topic": "string",
  "event_id": "string-unik",
  "timestamp": "ISO8601",
  "source": "string",
  "payload": {}
}
```

## Endpoint
- GET /health
  - Health check service.
- POST /publish
  - Menerima single event atau batch event.
  - Validasi skema event menggunakan Pydantic.
- GET /events?topic=...
  - Mengembalikan daftar event unik yang sudah diproses.
- GET /stats
  - Menampilkan metrik: received, unique_processed, duplicate_dropped, topics, uptime_seconds.

## Asumsi Desain
- Dedup key ditetapkan sebagai pasangan (topic, event_id).
- Event dengan key yang sama dianggap duplicate meskipun payload berbeda.
- At-least-once delivery diakomodasi dengan idempotent consumer + durable dedup store.
- Total ordering global tidak dipaksakan; timestamp dipakai untuk observasi urutan.

## Menjalankan Secara Lokal
1. Aktifkan virtual environment (opsional, direkomendasikan).
2. Install dependency:

```bash
pip install -r requirements.txt
```

3. Jalankan service:

```bash
python -m src.main
```

## Menjalankan Unit Test
```bash
python -m pytest -v
```

## Menjalankan Dengan Docker 
Build image:

```bash
docker build -t uts-aggregator .
```

Run container:

```bash
docker run -p 8080:8080 -e DEDUP_DB_PATH=/app/data/dedup.db uts-aggregator
```

## Docker Compose (Opsional Bonus)
File compose memisahkan dua service:
- aggregator: service utama API + consumer.
- publisher: simulator pengirim event duplikat (at-least-once simulation).

Jalankan:

```bash
docker compose up --build
```

Stop dan hapus volume:

```bash
docker compose down -v
```

## Uji Beban Minimum 5000 Event
Konfigurasi saat ini pada compose publisher:
- count: 5000
- duplicate-ratio: 0.2
- batch-size: 250

Sesudah eksekusi, cek:
- GET /stats untuk received, unique_processed, duplicate_dropped.
- GET /events?topic=... untuk verifikasi event unik.

## Struktur Repository
- src/: source code aplikasi.
- tests/: unit tests.
- Dockerfile: image build.
- docker-compose.yml: bonus Compose.
- report.md: laporan desain