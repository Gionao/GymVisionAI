# Stato del progetto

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
