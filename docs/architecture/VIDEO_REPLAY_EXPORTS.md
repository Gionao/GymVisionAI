# Player ed esportazioni · Step 08

Nell'Archivio apri il risultato di un'analisi completata e scegli **Apri player ed esportazioni**. Il selettore mostra le elaborazioni dello stesso filmato con modello e versione. Dopo l'aggiornamento esegui `alembic upgrade head` con la configurazione GymVision per applicare `0003_replay_proxy`. Il processo API usa l'interprete della posa configurato per leggere Parquet e decodificare immagini. Avvio e porte seguono la [guida web](ANGULAR_DASHBOARD.md).

## Temporizzazione e coordinate

Il worker conserva il filmato originale e pubblica due proxy H.264, pulito e annotato, con lo stesso indice di presentazione. Il proxy parte da zero. L'indice espone PTS di origine e proxy come stringhe intere e una base temporale razionale. La ricerca discreta non usa gli FPS nominali. Il frame-step richiede un PNG decodificato verificando l'uguaglianza esatta del PTS. La visualizzazione del MOV originale dipende dal supporto codec del browser. Nei run precedenti alla nuova revisione, confronto e riproduzione dell'overlay dinamico non sono disponibili. Restano MP4 elaborato e fotogrammi esatti dell'originale.

Il Canvas disegna nello spazio normalizzato del frame orientato. Il rettangolo `contain` include le bande laterali o orizzontali e video, immagine e Canvas condividono la trasformazione di zoom e posizione. Il confronto affianca il proxy pulito e quello annotato. Il playback allinea i due elementi in base al tempo osservato con correzione sopra 80 ms. I PNG del frame-step usano lo stesso indice per entrambe le viste. I proxy contengono il solo stream video.

Il player precarica una sola pagina successiva di landmark appena quella corrente è disponibile. La lettura parte anche dopo un seek.

I marker automatici indicano cambi di stato del tracking e comparsa di segnali diagnostici. Le annotazioni manuali sono temporanee per il run aperto. Il player non assegna punteggi e non si arresta automaticamente in corrispondenza di un marker.

## Esportazioni

L'utente può scaricare MP4 annotato, JSON v1, CSV per landmark, Parquet, report prestazioni in JSON o testo e ZIP con una selezione di formati. JSON, Parquet e ZIP includono la configurazione tecnica ammessa, la versione del modello e lo schema. Il CSV usa timestamp in microsecondi, PTS e base temporale e contiene le coordinate normalizzate, source pixel e i punteggi nativi. Lo ZIP include la dimensione e lo SHA-256 di ogni file. Le risposte di export riportano lo SHA-256 effettivo nel campo `X-Checksum-SHA256`.

Il viso è disattivato nelle pagine di landmark e nei dati esportati per impostazione predefinita. L'attivazione per il Canvas è indipendente da quella per il download. L'MP4 annotato del worker esclude i landmark facciali ma conserva i pixel del filmato. Il Parquet scaricato dall'archivio è filtrato e il checksum della risposta descrive il file esportato. Lo SHA del registro artefatti identifica il file persistito dal worker. Nomi locali, chiavi di storage e campi di configurazione non ammessi restano fuori dagli export. Il report riporta la durata end-to-end disponibile dal worker, senza inferire latenza di posa o uso GPU.

Replay, immagini ed export sono soggetti ai controlli di loopback, organizzazione e consenso. I file di risposta generati vengono eliminati al termine della richiesta. Le esportazioni grandi usano file temporanei sul disco e hanno un limite di esecuzione di 5 minuti. La reattività su video lunghi e la compatibilità browser dipendono dalle risorse e dai codec locali.

## Verifica

La suite PostgreSQL usa un MOV sintetico a PTS variabili, verifica l'API da più viste, gli export e la revoca. I test TypeScript verificano la ricerca sulla timeline e il rettangolo di proiezione. Playwright usa la stessa fixture e un worker reale, con il percorso dell'interprete test definito da `GYMVISION_POSE_PYTHON`. Avvia PostgreSQL isolato, API e servizio live per la suite completa, lasciando libero il worker per la prova di annullamento. Per la riproduzione usa Edge su Windows o un browser con supporto H.264.

```powershell
npm.cmd --prefix apps/web test
npm.cmd --prefix apps/web run build
$env:GYMVISION_BROWSER_CHANNEL = 'msedge'
npm.cmd --prefix apps/web run e2e
```
