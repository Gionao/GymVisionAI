# Stato del progetto

## 30 novembre 2026 · Fase 01 / Step 10

Candidato sorgente locale `v0.1.0-rc.1` sul branch `feature/10-release-audit`. Tutti gli step 01–09 sono integrati in `develop` al merge `43a99f1`. Consultati prompt, AGENTS, ADR, stato e PDF tecnico con digest verificato.

Setup completo Windows con `-WithRuntime`, avvio migrazioni e live, test ripetibili con Compose isolato e script benchmark. I log HTTP riportano route parametriche. Pip 26.2.2 con hash e PyArrow 23.0.1 sostituiscono i pin segnalati dall'audit. Nel runtime pulito resta l'advisory Protobuf `PYSEC-2026-1805`, duplicato nell'output di pip-audit. MediaPipe 0.10.21 richiede Protobuf <5 e le versioni corrette indicate superano quel vincolo.

Setup da sorgente estratto, bootstrap, verifica pesi e secondo setup con hash `.env` invariato. Eseguiti il ciclo Alembic e la suite isolata. Superati 55 test Python, 16 subtest, 5 unitari TypeScript e 6 scenari Playwright. Il benchmark PowerShell ha prodotto tre report sintetici locali. Build, regressioni Docker PowerShell, controllo file Git, pip check, audit lock API e audit npm di produzione riusciti. [Rapporto test](TEST_REPORT.md)

Gate aperti per CI dello Step 10, dipendenze, diritti di distribuzione e prove hardware fisiche. L'archivio è destinato alla revisione interna. La release pubblica e il merge in `main` restano sospesi. [Rapporto finale](PHASE_01_FINAL_REPORT.md) · [Checklist](RELEASE_CHECKLIST.md)

### Revisione qualità dello Step 10

Riesaminato il diff rispetto a `develop` (`43a99f1`), riletti AGENTS, prompt, PDF e ADR. La suite d'integrazione usa ora il template Compose e imposta esplicitamente pesi locali e limite upload. La regressione ha usato valori esterni deliberatamente incompatibili e verificato il loro ripristino. La suite ha superato 55 test Python, 16 subtest e 6 scenari Playwright. Sono passati anche i 5 test unitari frontend, la build e le regressioni PowerShell. La scansione del tree Git non ha segnalato file sensibili o blob storici di almeno 1 MiB.

L'audit ripetuto del runtime pulito continua a indicare `PYSEC-2026-1805` in Protobuf 4.25.9. Nessuna nuova misura prestazionale. Le condizioni per la promozione e le verifiche hardware fisiche restano aperte. [Checklist](RELEASE_CHECKLIST.md)

## 30 novembre 2026 · Fase 01 / Step 09

Step 08 integrato tramite PR #9 e #10. Il branch `feature/09-dataset-benchmarks` parte da `develop` al merge `d83e7c5`. Verificati prompt, ADR, stato e PDF locale con digest corrispondente. La baseline Knowledge Base non era disponibile nei riferimenti locali o nelle Pages e negli Spaces accessibili.

La migrazione `0004_dataset_versions` aggiunge manifest versionati con SHA-256, classificazione, pseudonimi e riferimenti delle autorizzazioni. Analisi e training sono distinti. La revoca invalida tutte le versioni coinvolte e i collegamenti emessi. Il workflow registra la conferma di verifica delle copie. La UI offre lista e creazione delle versioni, revoca e download per annotazione.

Eseguiti tre benchmark CPU `step09-synthetic-v1` su Windows nativo, Python 3.12.10, MediaPipe 0.10.21, PyAV 15.1.0. Non erano disponibili filmati di adulti con autorizzazione verificabile. Con la fixture sintetica illustrazione, mediana/p95 in ms: Lite 65,70/74,96, Full 75,20/90,72, Holistic 115,90/149,55. Nella prova video di 60 frame gli FPS di apertura, decodifica e inferenza sono 18,64, 14,80 e 11,38 rispettivamente. L'accuratezza resta non misurata in assenza di ground truth. OKS, qualità temporale, drop camera, VRAM ed energia restano aperti. [Confronto](research/POSE_MODEL_COMPARISON.md)

Su PostgreSQL 16.16 isolato e Edge, superati 53 test Python e 11 subtest, 5 unitari TypeScript e 6 scenari Playwright. Superate build Angular, regressioni PowerShell, SQL Alembic, pip check e audit npm di produzione. Verificati deduplica, hash, rifiuto dei link dopo revoca, training separato e conferma delle copie. L'import in installazioni CVAT e Label Studio non è stato eseguito. La CI remota e il merge restano da eseguire dopo pubblicazione e approvazione. [Protocollo](research/DATASET_PROTOCOL.md)

### Revisione qualità dello Step 09

Riesaminati diff rispetto a `develop` (`d83e7c5`), prompt, specifiche, PDF tecnico e ADR. Il calcolo PCK rifiuta ora una coordinata dichiarata visibile se non è numerica, finita o interna al frame orientato. La regressione include valori fuori quadro e tipi non ammessi. I record sintetici eseguiti senza ground truth restano invariati. Il controllo del tree Git per formati, dimensioni e pattern di credenziali non ha generato segnalazioni.

Le regressioni locali hanno superato 54 test Python, 16 subtest, 5 unitari TypeScript e 6 scenari Playwright su Edge. Da validare l'import in CVAT e Label Studio e le misure di qualità su annotazioni autorizzate. La PR e la CI remota attendono la pubblicazione del branch. Nessuna nuova misura prestazionale è stata raccolta in revisione.

## 30 novembre 2026 · Fase 01 / Step 08

Player e formati di export implementati su `feature/08-video-player-exports`, da `develop` al merge `5ad6ae6` della PR #8. Consultati AGENTS, prompt, ADR e riferimento PDF locale, con digest corrispondente al registro.

Il player seleziona run e modello e sincronizza i due proxy H.264 via indice PTS. Il frame-step decodifica il fotogramma esatto, anche per gli originali con PTS non nullo. Il Canvas espone livelli indipendenti. I marker indicano qualità, tracking e annotazioni temporanee. L'export comprende MP4, JSON, CSV, Parquet, rapporti e ZIP con manifest e checksum. Coordinate facciali escluse per impostazione predefinita. La migrazione `0003_replay_proxy` registra il proxy pulito.

Su Windows con PostgreSQL 16.16 isolato, FFmpeg 7.1.1, PyAV 15.1.0, Node 22.22.3 e Angular 21.2.26, superati 50 test Python e 11 subtest, 5 test unitari TypeScript e 5 scenari Playwright su Edge. Superate build, regressioni PowerShell, generazione SQL Alembic, `pip check` e audit npm di produzione. Sul MOV sintetico verificati 7 PTS con origine a 1 s e intervalli diseguali, gli stessi istanti sui due proxy e corrispondenza tra lo snapshot ruotato di 90° e il decoder. Il bundle iniziale rilevato è 269,13 kB. La prima integrazione aveva rilevato il vincolo DB per il proxy pulito, corretto con la migrazione.

Confronto disponibile quando il run comprende il proxy pulito. Gli originali dipendono dal codec supportato dal browser. Restano da caratterizzare Safari, Firefox, clip lunghe e prestazioni su materiali autorizzati. Le prove sintetiche non misurano validità ginnica, latenza di inferenza o GPU. Lo Step 09 richiede integrazione in `develop`, dopo CI obbligatoria verde e approvazione del merge. [Guida tecnica](architecture/VIDEO_REPLAY_EXPORTS.md)

### Revisione qualità dopo il merge

Lo Step 08 è integrato in `develop` con il merge `ecf8efb` della PR #9. I job obbligatori Windows e PostgreSQL del run 46451707390 sono passati. La revisione ha usato il diff tra i genitori del merge, insieme al prompt, agli ADR e al PDF locale. Nel branch `feature/08-replay-quality` il player anticipa il caricamento della pagina successiva di landmark. La modifica riduce il rischio di interruzioni dell'overlay al cambio di pagina. Restano aperte le prove su clip lunghe, Safari e Firefox. Non sono state misurate nuove prestazioni. La regressione locale ha superato 50 test Python e 11 subtest, 5 unitari TypeScript e 5 scenari Playwright. Build Angular, controlli PowerShell, pip check e audit npm di produzione riusciti.

## 30 novembre 2026 · Fase 01 / Step 07

Dashboard implementata su `feature/07-angular-dashboard` da `develop` sincronizzato, con Step 06 integrato dalla PR #6 (`fb5a9fe`). Consultati i prompt locali di Fase 01, gli ADR e il PDF di 23 pagine con SHA-256 corrispondente al registro.

Angular 21.2.26, CLI 21.2.31 e TypeScript 5.9.3 in modalità strict, Node 22.22.3 e Playwright 1.58.2 su Windows. Dashboard, nuova analisi, Live Studio, archivio e impostazioni accedono ai servizi locali. Il pairing usa la pagina HTTPS dello Step 06. Il dataset indica l'API mancante. Il benchmark riporta misure CPU storiche attribuite al rapporto dello Step 02.

Verifiche locali con PostgreSQL 16.16 in un progetto Compose effimero, FFmpeg 7.1.1 e fixture sintetiche. Superati 49 test Python e 11 subtest, 3 test unitari frontend e 4 scenari Playwright su Edge. Superate build Angular, regressioni PowerShell, `pip check` e audit npm di produzione. Bundle iniziale 268,29 kB e trasferimento stimato dal builder 75,95 kB. Playwright ha verificato upload e annullamento, archivio e download, layout a 375 px, tastiera, anteprima live, registrazione, overlay e rifiuto delle origini esterne. Il test di integrazione verifica inoltre emissione QR, revoca e filtro delle sessioni dopo revoca del consenso.

Corrette la collisione tra route web e proxy live, la gestione del focus al primo accesso e l'anteprima con overlay disattivato. L'audit completo npm segnala 16 voci moderate del tooling di sviluppo. Nessuna nuova misura scientifica. Il pairing su telefono fisico dalla nuova UI e una verifica visiva estesa ad altri browser non sono stati ripetuti nello Step 07. L'esecuzione locale in Edge e le prove WebRTC software coprono la regressione di base.

Accettazione tecnica locale raggiunta per i percorsi disponibili. Il passaggio allo Step 08 richiede CI verde e approvazione del merge in `develop`. [Avvio e verifiche](architecture/ANGULAR_DASHBOARD.md)

### Revisione qualità dello Step 07

Riletti AGENTS, prompt Step 07, specifiche Fase 01, ADR e sezioni del PDF tecnico rilevanti per il frontend. Riesaminato il diff rispetto a `origin/develop` (`fb5a9fe`). Le letture periodiche del servizio live hanno ora un timeout di 4 secondi. Playwright verifica lo stato di errore con una risposta sospesa e il recupero al ripristino del servizio. La scansione di formati, dimensioni e pattern di credenziali nei file tracciati non ha prodotto segnalazioni.

Su Windows con Edge e PostgreSQL in Compose dedicato sono passati 49 test Python e 11 subtest, 3 test unitari frontend e 4 scenari Playwright. Anche build, regressioni PowerShell, `pip check` e audit npm di produzione sono riusciti. La build ha generato 268,29 kB iniziali, con 75,94 kB di trasferimento stimato. Restano la prova del QR su telefono fisico dalla nuova UI e l'estensione ad altri browser. Il catalogo dataset dipende dall'API prevista nello Step 09. La CI remota e l'approvazione del merge precedono lo Step 08.

La prima CI della PR #8 ha superato il job Windows. Il job PostgreSQL ha rilevato che l’ambiente di integrazione ometteva la dipendenza QR della cattura. Il workflow installa ora i requisiti completi di `live_capture` e riesegue il test senza escluderlo.

## 30 novembre 2026 ? Fase 01 / Step 06

Step 05 integrato in develop con la PR #5, commit 7a1b158. Il branch feature/06-live-capture aggiunge la console Windows, la registrazione originale con timeline, Pose Lite CPU progressivo e il pairing WebRTC locale per Safari, Samsung Internet e Chrome. La revisione PostgreSQL 0002_mobile_camera aggiunge il tipo smartphone e conserva le camere iphone esistenti.

Su Windows, Python 3.12.10, PyAV 15.1.0, aiortc 1.14.0 e FFmpeg 7.1.1. La suite con pytest ha prodotto 44 test passati, 3 saltati e 11 subtest passati. Verificati MP4 sintetico, PTS, timeout, riconnessione, sovraccarico, WebRTC con peer software e ingest RTMP locale con publisher sintetico. Console nativa HTTP 200 su loopback, pip check e SQL Alembic offline di upgrade e downgrade riusciti. Il daemon Docker non risponde sulla named pipe, quindi i tre test PostgreSQL non sono stati eseguiti.

**Step 06 concluso con successo e accettato dal responsabile del progetto.** La chiusura comprende le verifiche già eseguite e documenta i limiti residui. Il PDF tecnico locale è stato consultato con digest corrispondente. [Avvio e matrice](architecture/LIVE_CAPTURE.md)

### Verifica aggiuntiva · 30 novembre 2026

Con Docker attivo, ciclo Alembic e suite Windows completati su PostgreSQL 16.16 in un progetto Compose temporaneo. Passati 49 test e 11 subtest, inclusi persistenza della sessione live, revoca del consenso e decodifica MPEG-TS sintetica. Verificato anche il flusso WebRTC dalla pagina HTTPS in Edge con camera simulata. DirectShow ha enumerato i dispositivi senza acquisire immagini. iPhone 13 con Safari verificato su LAN con registrazione, posa e revoca. Verificata anche la webcam integrata Acer a 640 × 480 e 29,7 FPS osservati, con registrazione, posa e riapertura. Sul Galaxy con Chrome sono riusciti pairing, ricezione, posa e revoca. La registrazione si è interrotta al cambio di risoluzione. Samsung Internet resta non testato. [Evidenze e matrice](architecture/LIVE_CAPTURE.md)

## 28 novembre 2026 · Fase 01 / Step 05

Step 04 integrato in `develop` con il merge `5368dca` della PR #4. Il branch `feature/05-backend-persistence` aggiunge revisione Alembic, API v1, upload e download locali, consensi, storico, WebSocket degli stati e worker PostgreSQL a slot singolo.

Su Windows sono passati 12 test API/locali, regressioni PowerShell, build Angular e `pip check`. Alembic ha generato il DDL offline. I 3 test PostgreSQL richiedono il database Compose dedicato e vengono eseguiti nella CI su runner effimero. Il daemon Docker locale resta indisponibile. Il PDF tecnico di 23 pagine è stato letto con digest corrispondente al riferimento. [Contratti e avvio](architecture/BACKEND_PERSISTENCE.md)

## 28 novembre 2026 · Fase 01 / Step 04

Step 03 integrato in `develop` con il merge `238d760` della PR #3. Il branch `feature/04-pose-tracking` collega il lettore video agli adapter Pose Lite, Full e Holistic CPU e produce Parquet, overlay MP4 e mapping temporale e spaziale. I segnali di qualità distinguono misure ed euristiche. Lo smoothing opzionale preserva i punti grezzi.

Su Windows sono passati 6 test tracking, 7 pose, 8 video e 7 API, più regressioni PowerShell e build Angular. I test includono sospensione con due soggetti sintetici, ROI manuale, perdita e recupero, reset, coordinate e sincronizzazione VFR. La validazione su filmati ginnici autorizzati e le prestazioni pose su GPU restano aperte. Lo Step 05 richiede l'integrazione dello Step 04 in `develop`. [Comandi e verifiche](architecture/POSE_TRACKING.md)

## 28 novembre 2026 · Fase 01 / Step 03

Step 02 integrato in `develop` con il merge `a6986cb` della PR #2. Il branch `feature/03-video-processing` aggiunge probe MP4/MOV, lettura incrementale RGB24 su CPU, limiti, checksum e proxy MP4 H.264 con mapping temporale e spaziale.

Su Windows sono passati 8 test video, incluso HEVC, con timeline e PTS confrontati con FFprobe. Edge headless ha decodificato un frame del proxy sintetico. Sono passati anche i 7 test API, i 7 test pose, le regressioni PowerShell e la build Angular. Restano da provare i filmati iPhone slow motion autorizzati e altre combinazioni di codec, metadati e browser. Per lo Step 04 serve l'integrazione dello Step 03 in `develop`. [Pipeline e misure](architecture/VIDEO_PIPELINE.md)

## 28 novembre 2026 · Fase 01 / Step 02

Step 01 integrato in `develop` con il merge `ce926f8` della PR #1. Il bootstrap ha superato i job CI Windows e PostgreSQL, che ha eseguito `SELECT 1` sul runner Linux. La prova Docker nativa sul PC Windows resta aperta.

Step 02 implementato su `feature/02-model-evaluation`. Pose Lite, Full e Holistic Solutions hanno eseguito inferenze reali su CPU. Sette test di contratto e smoke sono passati. Il calcolo di prova è riuscito su CPU e CUDA con PyTorch 2.7.1+cu128 e ONNX Runtime 1.22.0. Il profilo ONNX conferma il provider effettivo. Il fallback pose da GPU a CPU è esplicito e testato.

I benchmark sintetici e il confronto documentale dei candidati sono pubblicati nel [rapporto di valutazione](research/POSE_MODEL_EVALUATION.md). Restano aperte accuratezza ginnica, rilevamento positivo delle mani e prestazioni della posa su GPU. Holistic Tasks è bloccato da un arresto nativo. Per lo Step 03 serve l'integrazione dello Step 02 in `develop`.

## 28 novembre 2026 · Fase 01 / Step 01

Bootstrap implementato in `C:\Project\GymVision` sul branch `feature/01-project-bootstrap`. Accettazione parziale per l'avvio effettivo del DB e per le verifiche GitHub. Il workspace iniziale era vuoto, senza AGENTS, ADR o stato precedenti. Il [PDF tecnico](reference/README.md) è stato consultato e il perimetro del prompt governa la release.

### Ambiente rilevato

| Strumento | Esito |
| --- | --- |
| Git / PowerShell | 2.56.1.windows.1 / 5.1.26100.10068 |
| Python / pip | 3.12.10 / 25.0.1 nel venv |
| FastAPI / Starlette / Uvicorn / Pytest | 0.155.0 / 1.3.1 / 0.40.0 / 9.0.3 |
| Node / npm | 22.22.3 / 10.9.8 portatili sotto `.runtime`, fuori da Git |
| Angular / CLI / TypeScript | 21.2.26 / 21.2.31 / 5.9.3 |
| FFmpeg | 7.0 |
| NVIDIA | RTX 4060 Laptop, driver 621.40, 8188 MiB via `nvidia-smi` |
| Docker | Compose 2.40.3 standalone per la validazione statica. Docker CLI e daemon locale indisponibili |
| GitHub CLI | Assente dal PATH. Autenticazione e disponibilità del nome da verificare prima della creazione |

PowerShell richiedeva `RemoteSigned` limitato al processo. Il repository è stato inizializzato dall'account sandbox. Le verifiche successive hanno usato `git -c safe.directory=C:/Project/GymVision` per la singola invocazione.

### Verifiche

- Installazione da lockfile e analisi sintattica di tutti e sei gli script PowerShell.
- Cinque test Pytest passati e build Angular riuscita con `scripts/test.ps1`. Smoke HTTP 200 su `/health` e pagina Angular, log di accesso JSON e rifiuto di una porta TCP occupata.
- `docker compose config --quiet` via Compose standalone. Verificati tag e digest nel registro, bind loopback, progetto dedicato e volume `gymvision-ai_pgdata`.
- PostgreSQL, query SQL e arresto del servizio non verificati localmente. Compose non trova il daemon sulla named pipe Windows. Il workflow include avvio, healthcheck e query `SELECT 1`.
- `pip check` superato, audit del lock Python e audit npm di produzione con zero segnalazioni. L'audit npm completo conta 16 segnalazioni moderate, originate da due advisory sulle dipendenze transitive di sviluppo della CLI. È stata mantenuta la serie Angular 21 LTS.
- GPU enumerata. CUDA e fallback CPU da verificare nello Step 02 con il runtime di inferenza. Playwright previsto nello step della dashboard.
- Git ignora configurazione e dati operativi locali. Il test usa solo input sintetici.

### GitHub e passaggio allo Step 02

`main` e `develop` puntano al commit iniziale, con il bootstrap sul feature branch. Remote assente. Push, PR e CI ospitata non eseguiti. Il testo della [PR verso develop](PR_STEP_01.md) è pronto. Completare verifica DB e review e integrare lo Step 01 in `develop` prima della valutazione dei modelli.

I prompt comparsi in `docs/references/` durante il lavoro sono rimasti locali e fuori dal commit.

### Revisione qualità · 28 novembre 2026

Riletti AGENTS, PDF (23 pagine e SHA-256 corrispondente), specifiche della fase, ADR e stato. Revisionato il diff `develop...feature/01-project-bootstrap`, inclusi script, lockfile e workflow. Lo Step 01 resta **parzialmente accettato**.

- Corrette la risoluzione delle porte fra verifica e avvio, la selezione dell'endpoint Docker locale, l'attesa TCP del DB e la perdita dei traceback nei log JSON. L'arresto ora segnala l'assenza del file di configurazione richiesto.
- `doctor.ps1`, `setup.ps1` e `test.ps1` rieseguiti su Windows. Il setup ha preservato l'hash di `.env`. Sette test Pytest passati in 0,51 s. Build Angular riuscita in 3,276 s con bundle iniziale di 92,07 kB e trasferimento stimato dal builder di 27,60 kB.
- Regressioni PowerShell riuscite dopo la correzione del fixture, con CLI Docker simulata soltanto nel processo di test. Verificati rifiuto di endpoint remoti, conflitto di porta, cambio porta a DB attivo, avvio senza ricreazione e comando di arresto limitato a GymVision. Smoke HTTP reale 200 su API e web, log di accesso JSON e listener occupato preservato.
- `pip check`, audit Python, audit npm di produzione, sintassi PowerShell e validazione statica Compose riusciti. L'audit npm completo termina con 16 voci moderate (due advisory diretti su `glob` e `minimatch` nel tooling CLI). Le dipendenze restano sulla serie Angular 21 LTS.
- Controllati file tracciati, dimensioni e pattern di segreti e dati identificativi. I soli dati simulati sono nei test. L'endpoint `/health` verifica il processo API e la pagina Angular è informativa. Nessuna inferenza o metrica scientifica misurata.
- La prova di collegamento alla named pipe Docker non è riuscita. Avvio reale, query SQL e arresto PostgreSQL restano da eseguire con un daemon disponibile. CI ospitata non eseguita. GitHub non ha un remote configurato e il repository non è risultato nella ricerca del namespace autenticato; rimane la bozza locale della PR.

Prima dello Step 02 servono la verifica PostgreSQL, una destinazione GitHub autorizzata, CI verde e approvazione del merge verso `develop`. La revisione si ferma allo Step 01.
