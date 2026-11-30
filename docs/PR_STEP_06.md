# Step 06 · Cattura live Windows e pairing smartphone

Base `develop`, branch `feature/06-live-capture`. Step 06 concluso con successo e accettato con i limiti riportati di seguito.

## Modifiche

- Console su loopback con una sorgente attiva, anteprima, registrazione MP4 con PTS e inferenza progressiva Pose Lite CPU.
- Segnalazione WebRTC via HTTPS sulla LAN, QR monouso, revoca e video senza audio per Safari, Samsung Internet e Chrome.
- Inventario con tipo `smartphone`, sessioni collegate allo storage dello Step 05, HTTP MPEG-TS con allowlist e ingest RTMP sperimentale su loopback.

## Evidenza

- Windows, Python 3.12.10, FFmpeg 7.1.1. Suite locale con 49 test passati e 11 subtest passati. Smoke HTTP 200, `pip check` e ciclo Alembic su PostgreSQL 16.16.
- Verificati il percorso WebRTC in Edge con camera simulata e la decodifica MPEG-TS su fixture. Verificato iPhone 13 con Safari su LAN. Verificata la webcam integrata Acer con registrazione, posa e riapertura. Su Samsung Galaxy con Chrome sono riusciti pairing, ricezione, posa e revoca. Resta da verificare la registrazione con risoluzione stabile. Restano le prove su altre camere. RTSP resta aperto per l'isolamento della destinazione dopo redirect.

[Checklist hardware e comandi](architecture/LIVE_CAPTURE.md)
