# Step 06 · Cattura live Windows e pairing smartphone

Base `develop`, branch `feature/06-live-capture`. Richiesta di revisione con accettazione parziale.

## Modifiche

- Console su loopback con una sorgente attiva, anteprima, registrazione MP4 con PTS e inferenza progressiva Pose Lite CPU.
- Segnalazione WebRTC via HTTPS sulla LAN, QR monouso, revoca e video senza audio per Safari, Samsung Internet e Chrome.
- Inventario con tipo `smartphone`, sessioni collegate allo storage dello Step 05, HTTP MPEG-TS con allowlist e ingest RTMP sperimentale su loopback.

## Evidenza

- Windows, Python 3.12.10, FFmpeg 7.1.1. Suite locale con 44 test passati, 3 saltati e 11 subtest passati. Smoke HTTP 200, `pip check` e migrazione SQL offline.
- Restano le verifiche PostgreSQL con Docker attivo, iPhone 13, Samsung Galaxy e camere reali. RTSP resta aperto per l'isolamento della destinazione dopo redirect.

[Checklist hardware e comandi](architecture/LIVE_CAPTURE.md)
