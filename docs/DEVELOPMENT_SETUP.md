# Ambiente Windows

## Prerequisiti

Usare Git, PowerShell 5.1 o successivo, Python 3.12 con launcher `py`, Node.js 22.22.3 con npm 10 e Docker Desktop con Compose v2 quando serve il DB. FFmpeg e il driver NVIDIA si controllano con `doctor.ps1`. Consultare [lo stato](PROJECT_STATUS.md) per le versioni rilevate. Se servono installazione di Docker Desktop, abilitazione WSL 2 o aggiornamenti driver, eseguirli come operazioni amministrative concordate, fuori dagli script di GymVision.

Se Windows blocca gli script locali e la policy dell'organizzazione lo consente, usare `Set-ExecutionPolicy -Scope Process RemoteSigned` nel terminale corrente.

Nel workspace usato per il bootstrap, Node e npm portatili sono disponibili in `.runtime`. Per usarli dalla radice nella sessione corrente, eseguire `$env:Path = "$(Join-Path $PWD '.runtime');$env:Path"`.

## Installazione e avvio

1. Eseguire `.\scripts\doctor.ps1` e `.\scripts\setup.ps1`. Il setup crea `.venv` e `.env` con una password casuale al primo avvio. Conserva la configurazione esistente.
2. Eseguire `.\scripts\test.ps1`. L'opzione `-ApiOnly` vale sia per setup sia per test.
3. Con Docker avviato, eseguire `.\scripts\start.ps1 -Service db`. Il comando verifica la porta e attende l'healthcheck. Il nome del progetto Compose è `gymvision-ai`.
4. Avviare `.\scripts\start.ps1 -Service api` e `.\scripts\start.ps1 -Service web` in due terminali. Verificare `http://127.0.0.1:8765/health` e `http://127.0.0.1:4271/`.
5. Arrestare API e web con Ctrl+C nei rispettivi terminali. Eseguire `.\scripts\stop.ps1` per fermare il solo DB di GymVision preservandone il volume.

Impostare le porte con valori numerici in `.env`, una chiave per riga come in `.env.example`. Le variabili del processo prevalgono. API e web usano lo stesso lettore Python, mentre il controllo della porta DB usa la configurazione risolta da Compose. Gli script Docker selezionano un endpoint locale su named pipe Windows. Per riallineare una porta PostgreSQL modificata, fermare prima il servizio e poi riavviarlo. Conservare `.env` anche per l'arresto tramite Compose. Dopo la prima inizializzazione del volume, la rotazione della password richiede anche la modifica della password del ruolo nel DB.

## Dipendenze riproducibili

Il setup installa Python con `pip --require-hashes` e Angular con `npm ci`. Per ricalcolare il lock Python su Windows e Python 3.12, usare pip-tools 7.5.2 in un ambiente di manutenzione e lanciare dalla radice:

```powershell
python -m piptools compile --no-header --no-annotate --strip-extras --generate-hashes --output-file apps/api/requirements.lock apps/api/requirements.in
Push-Location apps/web
npm.cmd install --package-lock-only
Pop-Location
```

## Pubblicazione e PR

Con autorizzazione esplicita alla creazione del repository, verificare l'account con `gh auth status`, il nome disponibile nel namespace autorizzato e la visibilità privata. Dopo aver creato o ottenuto il remote, configurare `origin` con l'URL effettivo e pubblicare `develop` e il feature branch. Usare la bozza [PR Step 01](PR_STEP_01.md). Il push su `main` richiede autorizzazione separata.

Per i flussi web, il pairing e i test browser consulta la [guida Dashboard Angular](architecture/ANGULAR_DASHBOARD.md).
