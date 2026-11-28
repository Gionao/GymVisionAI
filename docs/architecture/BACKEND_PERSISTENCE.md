# Backend locale e persistenza

Lo Step 05 usa FastAPI e SQLAlchemy Core con PostgreSQL 16 nel progetto Compose `gymvision-ai`. Alembic gestisce la revisione `0001_persistence`. L'API e il worker girano nativamente su Windows. L'interprete pose è separato e viene avviato per ogni tentativo, con un solo slot di elaborazione.

## Avvio

```powershell
.\scripts\setup.ps1 -ApiOnly
.\scripts\start.ps1 -Service db
.\.venv\Scripts\python.exe -m alembic -c apps/api/alembic.ini upgrade head
.\scripts\start.ps1 -Service api
```

In un altro terminale predisporre l'ambiente `.runtime/tracking` e i bundle come nella [pipeline pose](POSE_TRACKING.md), quindi eseguire `.\scripts\start.ps1 -Service worker`. Configurare `GYMVISION_FFPROBE` se FFprobe non è nel PATH. Le impostazioni leggono `.env` e danno precedenza all'ambiente. `GYMVISION_POSE_PYTHON` accetta il percorso dell'interprete isolato. `GYMVISION_STORAGE` indica la radice locale dei file, di default `storage/`. `GYMVISION_MAX_UPLOAD_BYTES` vale 512 MiB per impostazione predefinita. Il tracciamento del codice usa il commit Git o `GYMVISION_CODE_VERSION` per build distribuite. Arrestare API e worker con Ctrl+C nei rispettivi terminali e usare lo script `stop.ps1` per il solo DB.

Il comando `upgrade head` è ripetibile. Per ispezionare il DDL usare `upgrade head --sql`. La CI verifica anche `downgrade base` e la nuova applicazione su un volume effimero. Il downgrade elimina le tabelle e i dati dello Step 05.

## Modello dati

Tutti gli ID di risorsa sono UUID eccetto le chiavi stabili del catalogo modelli. Le relazioni tra entità di organizzazione usano FK composte con `organization_id`. Le date sono `timestamptz` e le connessioni lavorano in UTC. La revisione inizializza l'organizzazione locale. L'API deriva l'organizzazione dalla modalità locale e il client non può specificarne una diversa.

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ ATHLETES : owns
    ORGANIZATIONS ||--o{ CAMERAS : configures
    ORGANIZATIONS ||--o{ DATASETS : scopes
    ORGANIZATIONS ||--o{ AUDIT_LOGS : records
    ATHLETES ||--o{ CONSENTS : grants
    ATHLETES ||--o{ VIDEOS : supplies
    ATHLETES ||--o{ CAPTURE_SESSIONS : uses
    CAMERAS ||--o{ CAPTURE_SESSIONS : records
    CAPTURE_SESSIONS o|--o{ VIDEOS : sources
    VIDEOS ||--|| MEDIA_ASSETS : stores
    VIDEOS ||--o{ ANALYSIS_JOBS : queues
    ANALYSIS_JOBS ||--o{ IDEMPOTENCY_KEYS : references
    ANALYSIS_JOBS ||--o{ ANALYSIS_RUNS : attempts
    ANALYSIS_RUNS ||--o{ POSE_ARTIFACTS : produces
    ANALYSIS_RUNS ||--o{ PERFORMANCES : records
    ATHLETES ||--o{ PERFORMANCES : performs
    MODELS ||--o{ MODEL_VERSIONS : versions
    MODEL_VERSIONS ||--o{ ANALYSIS_RUNS : runs
    DATASETS ||--o{ DATASET_VERSIONS : versions
    DATASET_VERSIONS ||--o{ EVALUATIONS : evaluates
    MODEL_VERSIONS ||--o{ EVALUATIONS : evaluates
```

Gli schemi sono `iam`, `athletes`, `capture`, `media`, `analysis`, `ml` e `audit`. L'anagrafica contiene pseudonimo e coppia opzionale di riferimenti esterni. Il registro consensi è append-only. I file originali, Parquet, overlay e mapping sono sul filesystem con chiavi generate e digest. Le sessioni di cattura, i dataset e le valutazioni dispongono delle tabelle iniziali. Le operazioni di acquisizione e gestione dataset appartengono agli step dedicati.

## Contratti API

L'API ascolta su `127.0.0.1`. OpenAPI è disponibile su `/docs` e `/openapi.json`. `GET /health` è il controllo del processo. I percorsi sotto `/api/v1` usano errori strutturati con `error.code` e `error.message`.

| Percorso | Uso |
| --- | --- |
| `GET /api/v1/health`, `/diagnostics`, `/models` | Readiness migrazioni, diagnostica locale e modelli |
| `GET/POST /api/v1/athletes`, `GET/POST /api/v1/athletes/{id}/consents` | Pseudonimi, dichiarazione adulto di test e registro consenso |
| `GET/POST /api/v1/videos`, `GET/DELETE /api/v1/videos/{id}`, `GET /api/v1/videos/{id}/download` | Upload, consultazione, ritiro e download |
| `POST /api/v1/analyses`, `GET /api/v1/analyses` | Accodamento con HTTP 202 e intestazione Location, storico |
| `GET /api/v1/analyses/{id}`, `POST .../{id}/cancel`, `GET .../{id}/runs`, `GET .../{id}/results` | Stato, annullamento, run e metadati risultati |
| `GET /api/v1/analyses/{id}/artifacts/{artifact_id}` | Download di un artefatto appartenente all'analisi |
| `GET/POST /api/v1/cameras`, `PUT /api/v1/cameras/{id}` | Configurazione inventario camere |
| `WS /ws/analyses/{id}` | Stato iniziale e variazioni di stato o richiesta annullamento |

L'upload usa corpo binario con `Content-Type: application/octet-stream` e query `athlete_id` e `filename`. I byte arrivano a blocchi, la dimensione è verificata anche senza Content-Length e FFprobe valida formato e codec. Upload identici per lo stesso atleta vengono deduplicati. L'analisi accetta `Idempotency-Key`. Ripetere la stessa richiesta conserva l'ID, riusarla con una configurazione diversa genera 409. I download supportano Range e richiedono accesso locale, appartenenza all'organizzazione e consenso attivo. Revoca e ritiro bloccano nuovi accessi e annullano job in corso o in attesa. Il ritiro è logico e preserva i file per la gestione locale. Le risposte download già iniziate seguono la richiesta che le ha autorizzate.

Host, peer e origini browser sono verificati su API e WebSocket. I file sono serviti da percorsi costruiti internamente, con contenimento sotto la radice gestita. La modalità locale si fida dei processi dello stesso PC. L'esposizione LAN richiede autenticazione, autorizzazione per risorsa e TLS prima di cambiare il bind.

## Coda locale

L'accodamento serializza la deduplica per organizzazione. Il worker ottiene un advisory lock PostgreSQL di sessione e acquisisce un job con `FOR UPDATE SKIP LOCKED`. La transazione di claim crea un run e un lease univoco. Il worker aggiorna l'heartbeat mentre attende il processo pose e può terminarlo per annullamento. Lo stato finale e gli artefatti diventano visibili in una sola transazione, vincolata al lease corrente. Ogni tentativo usa una directory distinta. Un risultato scritto senza commit resta invisibile al download. [SQLAlchemy e PostgreSQL](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html)

All'avvio, un nuovo titolare del lock marca i job rimasti in esecuzione come `interrupted` o `cancelled` quando già richiesto. Per riprovare un job interrotto o fallito inviare una nuova richiesta con una chiave nuova o senza chiave. Un run conserva SHA-256 della sorgente, versione modello e codice, schema, configurazione, durata, runtime e device effettivi quando disponibili. La capacità verificata per gli adapter pose è CPU. La richiesta GPU richiede fallback esplicito. Il lock limita la concorrenza a un job per database.
