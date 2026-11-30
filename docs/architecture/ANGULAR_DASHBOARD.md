# Dashboard Angular · Step 07

La dashboard Fase 01 usa Angular 21 e TypeScript con controlli strict, route lazy e un client HTTP tipizzato. La navigazione, il tema e le preferenze di overlay sono locali. I dati di analisi e di cattura provengono dai servizi GymVision.

## Avvio su Windows

Dalla radice del repository, in terminali separati, avvia il progetto Compose dedicato e applica le migrazioni come descritto nella [guida backend](BACKEND_PERSISTENCE.md). Poi esegui:

```powershell
.\scripts\start.ps1 -Service api
.\scripts\start.ps1 -Service worker
.\scripts\start.ps1 -Service web
.runtime\tracking\Scripts\python.exe -m live_capture
```

Apri `http://127.0.0.1:4271`. Il web server Angular inoltra `/api/v1/` verso FastAPI sulla porta 8765 e `/capture-control/` verso l'operatore live sulla porta 8016. Lo script web legge le porte web e API dalla configurazione esistente. Per usare una porta live diversa imposta `GYMVISION_LIVE_PORT` nell'ambiente del web e passa lo stesso valore a `live_capture --port`. Per configurare il pairing mobile, usa i parametri HTTPS già documentati per la [cattura live](LIVE_CAPTURE.md). Quando si avvia Angular direttamente con `npm run start` e porta personalizzata, allinea `GYMVISION_WEB_PORT` nei servizi API e live e passa `--port` al server Angular.

## Flussi

- **Dashboard e Impostazioni.** Salute del DB, catalogo dei modelli, diagnosi del worker, elenco camere, CPU documentata per la posa e GPU pose non verificata. L'interprete presente è un segnale diagnostico.
- **Nuova analisi.** Selezione di atleta e modello, upload binario MP4/MOV, annullamento del trasferimento, stato persistente della coda e annullamento del job. Registra prima un atleta adulto di test e il relativo consenso tramite l'API. L'avanzamento percentuale si riferisce ai byte inviati. La posa mostra lo stato del worker. Il campo facoltativo `apparatus` resta nei metadati dell'analisi e non modifica l'inferenza.
- **Live Studio.** Elenca le sorgenti configurate, accetta indice e modalità del dispositivo Windows, recupera anteprima e overlay, controlla registrazione e posa. Gli FPS camera provengono dal backend. Gli FPS di inferenza sono la differenza dei frame elaborati tra due letture, divisa per l'intervallo osservato. Latenza e drop derivano dai contatori esposti dalla cattura. I valori assenti sono indicati come non misurati.
- **Archivio.** Elenchi di filmati, sessioni e analisi accessibili al consenso corrente. I risultati riportano metadati del run e collegamenti ai file già prodotti dal backend. L'API limita gli elenchi a 50 voci per impostazione predefinita.
- **Dataset e Benchmark.** Il catalogo e la classificazione dataset attendono la relativa API. Benchmark mostra una selezione delle misure storiche su fixture sintetiche, con riferimento al [rapporto originale](../research/POSE_MODEL_EVALUATION.md).

Live Studio limita a 4 secondi le letture periodiche di stato, sorgenti e immagini. Le letture successive riprendono al ritorno del servizio.

## Confine LAN

API, proxy web e controllo live si avviano su loopback. Il proxy inoltra le intestazioni di origine ai servizi, che verificano il client locale, l'host e l'origine autorizzata. Le risposte API v1 e dell'operatore live usano `Cache-Control: no-store`. L'archivio mantiene il controllo del consenso per i download. Sulla LAN privata il servizio mobile HTTPS resta il punto di ingresso dedicato. L'app offre il link e il QR temporanei senza memorizzarli nello storage del browser. Il ricevitore usa il token una sola volta e la UI elimina il QR alla scadenza o all'attivazione della sorgente.

## Verifica riproducibile

```powershell
npm.cmd --prefix apps/web ci
npm.cmd --prefix apps/web test
npm.cmd --prefix apps/web run build
```

Per Playwright usa una istanza PostgreSQL GymVision dedicata ai test, applica le migrazioni, avvia API e cattura con i pesi locali della posa Lite e lascia spento il worker per verificare l'annullamento in coda. FFmpeg e FFprobe devono essere raggiungibili. Playwright avvia il web sulla porta definita da `GYMVISION_WEB_PORT`. Imposta le porte backend corrispondenti e usa Edge già presente su Windows:

```powershell
$env:GYMVISION_BROWSER_CHANNEL = 'msedge'
npm.cmd --prefix apps/web run e2e
```

In alternativa, installa Chromium con `npx playwright install chromium` da `apps/web` e lascia la variabile browser priva di valore. La suite crea un atleta sintetico e carica un MP4 generato da FFmpeg. Usare dati e storage di test dedicati.
