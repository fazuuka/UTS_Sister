# Laporan Implementasi: Pub-Sub Log Aggregator

## Ringkasan Sistem
Implementasi membangun layanan aggregator berbasis FastAPI dengan model publish-subscribe sederhana di dalam proses aplikasi. Event diterima melalui API, dimasukkan ke internal queue berbasis asyncio, lalu diproses consumer yang idempotent. Deduplication dilakukan menggunakan SQLite local-only dengan key unik (topic, event_id), sehingga event duplikat tidak diproses ulang dan ketahanan terhadap restart tetap terjaga.

## Arsitektur Implementasi
Komponen utama:
1. API layer untuk menerima publish request dan menyediakan endpoint observability.
2. In-memory queue untuk memisahkan laju ingest dan laju pemrosesan.
3. Consumer idempotent untuk dedup dan persistensi event unik.
4. Durable dedup store (SQLite) untuk correctness pascarestart.
5. Publisher simulator untuk menguji skenario at-least-once dan duplicate delivery.

Alur data:
1. Publisher mengirim single event atau batch event ke POST /publish.
2. Event tervalidasi lalu di-enqueue.
3. Consumer membaca queue dan melakukan insert dedup.
4. Event unik tersimpan; duplicate di-drop dan dicatat di log.
5. GET /events dan GET /stats dipakai untuk inspeksi hasil.

## Keputusan Desain dan Kaitan ke Bab 1-7

### Bab 1 - Karakteristik Sistem Terdistribusi
Desain mengasumsikan concurrency, latency variatif, dan partial failure sebagai kondisi normal. Karena itu, mekanisme dedup dan idempotency diposisikan sebagai kebutuhan inti, bukan fitur opsional (Tanenbaum & Van Steen, 2007, Bab 1).

### Bab 2 - Arsitektur
Pola publish-subscribe dipilih untuk menjaga loose coupling antara pengirim event dan pemroses event. Pemisahan ingest dan processing lewat queue membuat sistem lebih adaptif terhadap burst traffic (Tanenbaum & Van Steen, 2007, Bab 2).

### Bab 3 - Komunikasi dan Delivery Semantics
Model operasional yang dipakai adalah at-least-once behavior. Untuk menjaga correctness saat retry/redelivery, consumer dirancang idempotent dengan dedup key stabil (Tanenbaum & Van Steen, 2007, Bab 3).

### Bab 4 - Naming
Topic dipakai sebagai namespace logis, sedangkan event_id menjadi identitas event. Kombinasi (topic, event_id) dipakai sebagai primary key dedup untuk menghindari collision antar namespace topic (Tanenbaum & Van Steen, 2007, Bab 4).

### Bab 5 - Time dan Ordering
Sistem tidak memaksakan total ordering global. Timestamp event digunakan untuk konteks temporal, sedangkan correctness utama ditopang oleh idempotency + dedup, bukan urutan absolut semua event (Tanenbaum & Van Steen, 2007, Bab 5).

### Bab 6 - Fault Tolerance
Mitigasi failure mencakup durable dedup store, retry dengan backoff pada publisher simulator, health check service, dan logging duplicate untuk diagnosis operasional (Tanenbaum & Van Steen, 2007, Bab 6).

### Bab 7 - Consistency
State akhir event unik dicapai melalui idempotent processing. Walau ingest dapat mengalami duplicate dan out-of-order sementara, sistem dikondisikan menuju hasil akhir yang konsisten melalui dedup durable (Tanenbaum & Van Steen, 2007, Bab 7).

## Spesifikasi Endpoint
1. POST /publish
Menerima single event atau batch event JSON, memvalidasi schema, lalu enqueue event.

2. GET /events?topic=...
Mengembalikan daftar event unik yang sudah diproses, bisa difilter per topic.

3. GET /stats
Menampilkan received, unique_processed, duplicate_dropped, topics, dan uptime_seconds.

4. GET /health
Health check service.

## Idempotency, Dedup, dan Persistensi
Dedup store memakai SQLite dengan primary key (topic, event_id). Operasi insert memakai pola ignore-on-conflict agar duplicate tidak mengubah state. Karena data dedup tersimpan pada storage durable yang dipasang via volume container, event yang sama tetap ditolak meskipun service restart.

## Reliability dan Pengujian Beban
Publisher simulator mendukung duplicate ratio dan batch send untuk menguji skenario at-least-once. Konfigurasi Compose saat ini disetel untuk beban 5000 event dengan 20 persen duplikasi. Metrik verifikasi utama diambil dari endpoint stats: received, unique_processed, dan duplicate_dropped.

## Pengujian Unit
Pengujian menggunakan pytest (8 tests) mencakup:
1. Dedup correctness pada duplicate event.
2. Persistensi dedup setelah restart.
3. Validasi schema topic, event_id, timestamp.
4. Konsistensi data pada GET /events dan GET /stats.
5. Stress kecil batch dengan batas waktu wajar.

## Referensi
Tanenbaum, A. S., & Van Steen, M. (2007). Distributed systems: Principles and paradigms (2nd ed.). Pearson Prentice Hall.
