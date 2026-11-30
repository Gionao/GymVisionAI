# Rapporto test · Step 10

La prova automatica usa fixture sintetiche. I riferimenti alle prove manuali risalgono allo Step 06. Il candidato è stato preparato dopo l'integrazione degli step 01–09.

## Percorsi automatici

| Percorso | Evidenza |
| --- | --- |
| Setup Windows | Estrazione sorgente in directory separata senza configurazione, ambienti o pesi. Setup con runtime, ripetizione e confronto hash di `.env` |
| PostgreSQL | Progetto Compose isolato con nuova password, upgrade, downgrade e doppio upgrade. Verifica readiness |
| API e worker | Upload MP4 e MOV, deduplica, coda e annullamento, riacquisizione lease, fallback CPU, consenso e revoca |
| Replay ed export | Seek, frame-step PTS, confronto, rotazione, overlay, coordinate, MP4, JSON, CSV, Parquet, report e ZIP |
| Live | Sorgente sintetica, registrazione, inferenza, RTP/WebRTC software, ingest RTMP sintetico e decoder HTTP MPEG-TS |
| Dataset e benchmark | Versionamento, deduplica, hash, autorizzazioni separate, invalidazione e UI |
| Audit | Bind e origini loopback, log con route parametrica, regressioni PowerShell, SQL Alembic, audit dipendenze e Git |

## Risultati rilevati

Windows PowerShell 5.1, Python 3.12.10, Node 22.22.3 / npm 10.9.8, Docker Engine 29.9.3, PostgreSQL 16.16 e FFmpeg 7.1.1. Nel runtime pulito pip 26.2.2, PyArrow 23.0.1, PyAV 15.1.0 e MediaPipe 0.10.21. Il digest di `.env` è rimasto identico al secondo setup. Le integrazioni hanno superato 55 test Python, 16 subtest e 6 scenari Playwright su Edge. I test unitari web hanno superato 5 casi. La build iniziale ha prodotto 269,03 kB.

I comandi principali sono `scripts/doctor.ps1`, `scripts/setup.ps1 -WithRuntime`, `scripts/test.ps1`, `scripts/test.ps1 -Integration`, `scripts/benchmark.ps1 -Iterations 2 -Warmup 1`, pip-audit e npm audit. Lo smoke benchmark ha generato tre report con otto frame per modello e serve a verificare la procedura. Le misure comparative restano quelle dello [Step 09](research/POSE_MODEL_COMPARISON.md).

La revisione ha ripetuto la suite con percorso pesi inesistente e limite upload di un byte nell'ambiente chiamante. La suite ha utilizzato i valori di test e quelli esterni sono stati ripristinati.

## Manuali e aperti

La webcam integrata e iPhone 13 Safari sono stati provati nello Step 06, dalla console di cattura. Nel candidato attuale il browser automatizzato usa Edge e la cattura sintetica. Le prove fisiche su webcam, iPhone dalla dashboard, camera IP e dispositivi addizionali richiedono accesso al relativo hardware e materiale autorizzato. La matrice separa evidenza storica, automatizzata e non eseguita. [Compatibilità hardware](HARDWARE_COMPATIBILITY.md)

L'accuratezza ginnica su ground truth autorizzata, Safari e Firefox per il replay, import CVAT/Label Studio e throughput su clip lunghe restano verifiche aperte.
