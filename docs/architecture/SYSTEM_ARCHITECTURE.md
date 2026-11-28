# Architettura

FastAPI e Angular girano nativamente su Windows e ascoltano su loopback. L'endpoint `GET /health` verifica il processo API e `GET /api/v1/health` verifica la revisione del database. PostgreSQL è un servizio indipendente verificato con healthcheck Compose. Il volume e la rete appartengono al progetto Compose `gymvision-ai`. Le porte predefinite sono 8765, 4271 e 55432.

La configurazione di sviluppo usa `.env`. Il controllo preventivo legge la stessa porta usata da API, web o Compose. Gli script Docker operano tramite una named pipe locale. L'healthcheck PostgreSQL usa TCP per attendere il server che accetta connessioni dopo l'inizializzazione. L'API emette log JSON con data UTC, livello, logger e messaggio e include il traceback in caso di eccezione registrata. La scelta del backend di inferenza, i contratti dei dati e le migrazioni verranno valutati negli step pertinenti.

Il nucleo pose dello Step 02 vive in `ai/` e usa un ambiente Windows distinto da quello dell'API. Il frame RGB8, la topologia e i metadati di esecuzione sono definiti dal contratto `PoseEstimator`. Gli adapter MediaPipe verificati operano su CPU e dichiarano l'eventuale fallback. Il probe verifica CPU e CUDA nel runtime richiesto con un workload sintetico.

La pipeline video dello Step 03 vive in `video_processing/`. Usa FFprobe per l'ispezione e PyAV per la decodifica incrementale e la scrittura del proxy. Il contratto conserva timestamp di presentazione e trasformazione spaziale indipendentemente dalla posa. [Pipeline video](VIDEO_PIPELINE.md)

La pipeline dello Step 04 vive in `pose_tracking/` e connette lettura video, adapter, tracking temporaneo ed esportazione. Parquet e overlay derivano dagli stessi frame e preservano il mapping alla sorgente. [Pipeline pose](POSE_TRACKING.md)

Lo Step 05 aggiunge API v1 e persistenza PostgreSQL con SQLAlchemy e Alembic. Il worker locale applica gli adapter pose in un processo separato e pubblica metadati e riferimenti ai file dopo l'esecuzione. [Backend e persistenza](BACKEND_PERSISTENCE.md)

[ADR-0001](../decisions/ADR-0001-architecture.md) · [ADR-0002](../decisions/ADR-0002-pose-runtime.md) · [ADR-0003](../decisions/ADR-0003-video-pipeline.md) · [ADR-0004](../decisions/ADR-0004-pose-tracking.md) · [ADR-0005](../decisions/ADR-0005-backend-persistence.md)
