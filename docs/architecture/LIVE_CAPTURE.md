# Cattura live su Windows

La console gestisce una sorgente, una registrazione e un processo di inferenza attivi per istanza. Registrazione e inferenza hanno controlli indipendenti. L'anteprima mostra l'ultimo fotogramma ricevuto e un secondo riquadro mostra l'ultimo fotogramma analizzato con il suo overlay. Per cambiare ROI, arrestare la posa e riavviarla con le coordinate normalizzate L, A, R, B.

## Avvio

Predisporre l'ambiente isolato e il bundle Pose Lite come nella [pipeline pose](POSE_TRACKING.md). Eseguire dalla radice del repository.

```powershell
.\.runtime\tracking\Scripts\python.exe -m pip install -r live_capture/requirements.txt
.\.runtime\tracking\Scripts\python.exe -m pip install -r apps/api/requirements.lock
.\.runtime\tracking\Scripts\python.exe -m live_capture
```

Aprire `http://127.0.0.1:8016`. La sorgente sintetica è disponibile senza database. Per riprodurre una fixture MP4/MOV sintetica in tempo reale passare `--fixture <file>` e scegliere la sorgente `file`. Per usare una camera reale avviare il PostgreSQL dedicato, eseguire `alembic upgrade head` come nella [guida backend](BACKEND_PERSISTENCE.md), creare l'atleta adulto di test, acquisire il consenso e registrare la camera tramite l'API dello Step 05. La console richiede gli ID effettivi di camera e atleta. Il tipo `smartphone` è disponibile in aggiunta alle registrazioni `iphone` esistenti.

La console enumera i primi quattro indici DirectShow e mostra quelli aperti dal driver senza leggere frame in enumerazione. È possibile indicare fino all'indice 31. Larghezza, altezza e FPS opzionali sono richieste al driver. Stato e anteprima riportano risoluzione dei frame, modalità dichiarata dal driver e FPS osservati. Un worker terminabile isola i blocchi del driver.

## Smartphone

Configurare un indirizzo IPv4 privato del PC e un certificato TLS con SAN corrispondente al nome o all'indirizzo usato nel QR. Il certificato deve essere attendibile sia su iOS sia su Android. Configurare DNS locale se si usa un nome, limitare l'ingresso HTTPS e il traffico UDP WebRTC alla LAN autorizzata con la configurazione di rete del PC, e mantenere il servizio di controllo sul loopback.

```powershell
.\.runtime\tracking\Scripts\python.exe -m live_capture --lan 192.168.1.20 --subnet 192.168.1.0/24 --lan-name gymvision.lan --certificate <cert.pem> --key <key.pem>
```

Dal PC selezionare atleta e camera, generare il QR e aprirlo sul telefono. Toccare **Collega la camera** e concedere il permesso. La pagina mostra le impostazioni dichiarate dal browser. Leggere risoluzione e FPS effettivi dalla console PC. Il QR scade dopo 120 secondi ed è monouso. Revoca, chiusura della pagina e inattività chiudono il flusso. Generare un nuovo QR dopo la disconnessione. Il servizio LAN usa HTTPS solo per pagina e segnalazione, senza servizi STUN/TURN esterni. La risposta pubblica i soli candidati nella subnet autorizzata e nessun candidato in ingresso viene risolto o contattato a partire dall'offerta. L'audio è disabilitato.

## IP e RTMP

`--ip-config <file-locale>` consente alias verso stream HTTP MPEG-TS. Ogni voce ha `url`, `ip` (IPv4 privata letterale identica all'host nell'URL) e `port`. Passare l'alias come sorgente e usare una camera di tipo `ip`. Il client rifiuta redirect, URL con credenziali e host o porte fuori configurazione. FFmpeg tramite PyAV decodifica la risposta MPEG-TS senza accesso a URL secondari. Usare una rete camera controllata. HLS e RTSP restano fuori dalla build corrente. FFmpeg può aprire una destinazione diversa dopo un redirect RTSP, quindi la validazione del solo URL iniziale è insufficiente. [Implementazione RTSP FFmpeg 7.1.1](https://github.com/FFmpeg/FFmpeg/blob/n7.1.1/libavformat/rtsp.c)

Per RTMP sperimentale passare `--rtmp-port <porta>`, scegliere `rtmp` e associare un record camera `rtmp`. Avviare subito un publisher locale su `rtmp://127.0.0.1:<porta>/live/capture`. La versione FFmpeg autonoma deve essere nel PATH o indicata in `GYMVISION_FFMPEG`. L'ingest RTMP ascolta sul loopback, accetta un publisher per volta e non espone audio.

## Artefatti e misure

La directory predefinita è `storage/live` sotto la radice di storage configurata. La registrazione completa contiene `original.mp4`, `timeline.jsonl` e `status.json`. Il video è ricodificato da RGB senza overlay. Ogni riga temporale collega Source ID, Camera ID, indice del frame, tempo monotono del PC e PTS MP4 in microsecondi. Le acquisizioni reali registrano la sessione in PostgreSQL e pubblicano il video con il contratto di storage dello Step 05. `video-id.txt` collega il risultato al catalogo. Un duplicato riusa il video preesistente. I file live sono dati operativi e restano fuori da Git.

L'inferenza Pose Lite CPU usa il tracking dello Step 04 e produce JSONL progressivo con coordinate e segnali di qualità legati all'indice sorgente. Riduce il campionamento in base al tempo di servizio e mantiene al massimo un frame pendente o in elaborazione. La registrazione usa una coda separata da otto fotogrammi. In caso di coda piena conclude la registrazione con stato `overflow`, senza interrompere l'anteprima. Lo stato espone frame ricevuti, timeout, riconnessioni, scarti noti della sorgente, campioni saltati e latenza dell'ultimo frame elaborato o scritto nel processo locale. Quest'ultima decorre dalla ricezione sul PC. WebRTC espone anche pacchetti ricevuti e persi e jitter RTP, quando disponibili. La latenza camera-to-PC richiede invece una misurazione separata.

In una prova di circa 3 secondi con fixture RGB da 160 ? 120 e 30 FPS richiesti, il PC ha ricevuto 60 frame a 19,8 FPS osservati. La registrazione, avviata dopo il primo frame, ne ha scritti 59 con zero scarti, mentre Pose Lite CPU ne ha analizzati 10 e saltati 49. Dalla ricezione sul PC, le latenze dell'ultimo campione sono state 0,65 ms per la scrittura e 33,52 ms per la posa. Sono misure puntuali di una fixture, senza verifica dell'accuratezza della posa o della latenza camera-to-PC.

## Verifica del 30 novembre 2026

Docker Engine 29.9.3 e PostgreSQL 16.16 hanno permesso la suite completa su Windows con un progetto Compose temporaneo su loopback. Il ciclo Alembic ha applicato, rimosso e riapplicato lo schema, poi ha ripetuto l'upgrade. Il nuovo test verifica inventario smartphone, collegamento del video alla sessione, download dell'MP4 e interruzione della cattura e del download dopo la revoca del consenso. La suite ha riportato 49 test passati, 11 subtest passati e 4 avvisi di deprecazione.

La prova Edge headless ha attraversato la pagina HTTPS e la segnalazione JavaScript con camera simulata. Il browser ha riportato 1280 × 720 a 20 FPS. Il ricevitore ha osservato 640 × 360 e 24,1 FPS su 11 frame iniziali.

La prova su iPhone 13 con Safari ha ricevuto 50 frame a 360 × 640 e 25,0 FPS osservati. La coda WebRTC ha scartato 2 frame. Il contatore RTP riportava 47 pacchetti ricevuti e 0 persi all'ultimo campionamento. La registrazione ha scritto 40 frame senza scarti al checkpoint, la posa ha elaborato 5 campioni e ne ha saltati 31. L'MP4 è stato pubblicato nel catalogo e il file di coordinate era presente. La revoca ha chiuso il flusso. Le versioni iOS e Safari non sono state rilevate.

La webcam integrata ACER HD User Facing, indice DirectShow 0, ha consegnato 51 frame a 640 × 480 e 29,7 FPS osservati con 30 FPS richiesti. La registrazione ha scritto 44 frame senza scarti di coda, con PTS MP4 identici a quelli della timeline. La posa ha elaborato 11 campioni e ne ha saltati 32 al checkpoint. Anteprima, overlay, coordinate, pubblicazione dell'MP4, rilascio e riapertura con nuovi frame sono stati verificati. Il driver non esponeva un conteggio delle perdite della sorgente.

La prova su Samsung Galaxy con Chrome per Android ha verificato pairing, ricezione video, inferenza progressiva e revoca. Nei risultati della posa sono comparse tre risoluzioni nel corso della stessa sessione (720 × 1280, 540 × 960 e 360 × 640). Al checkpoint il PC aveva ricevuto 372 frame a 17,5 FPS osservati, con zero scarti dalla coda WebRTC e zero pacchetti RTP persi nel campionamento. La posa aveva elaborato 148 campioni. La registrazione si è fermata dopo 16 frame al cambio di dimensioni e l'MP4 non è stato pubblicato nel catalogo. Restano da verificare la registrazione dopo la stabilizzazione del flusso e la gestione del cambio di modalità durante la registrazione. Modello Galaxy e versioni di Android e Chrome non rilevati.

## Matrice e verifica manuale

| Sorgente | Stato | Evidenza o verifica rimanente |
| --- | --- | --- |
| Sintetica e MP4 riprodotto come stream | Verificato | Timestamp, registrazione, PTS, sovraccarico, inferenza Pose Lite CPU |
| WebRTC con peer sintetico Python | Verificato | Ricezione video, riuso token rifiutato, revoca e rilascio |
| Edge 158.0.4370.45 su Windows | Verificato | Camera simulata, HTTPS con chiave pubblica associata al certificato di test, WebRTC senza tracce audio e revoca |
| iPhone 13 con Safari | Verificato | LAN e CA di test, stream 360 × 640, registrazione, posa progressiva e revoca |
| Samsung Galaxy con Samsung Internet | Non testato | Prova con dispositivo, certificato attendibile e rete reale |
| Samsung Galaxy con Chrome | Verifica parziale | Pairing, ricezione, posa e revoca riusciti. Il cambio di risoluzione ha interrotto la registrazione |
| ACER HD User Facing, webcam integrata | Verificato | DirectShow 0, 640 × 480, 29,7 FPS osservati, registrazione, posa e riapertura |
| USB, virtuale, scheda di acquisizione | Non testato | Enumerate NVIDIA Broadcast e OBS Virtual Camera, acquisizione da provare |
| HTTP MPEG-TS | Sperimentale | Decodifica di 8 frame sintetici MPEG-TS e blocco redirect verificati. Camera IP reale da provare |
| RTMP su loopback | Sperimentale | Publisher sintetico FFmpeg verificato |
| RTSP | Non testato | D-Link DCS-2230 risponde a DESCRIBE autenticato e dichiara H.264. Riproduzione e adapter GymVision da verificare |

Per ogni dispositivo annotare modello, sistema, browser o driver, risoluzione richiesta ed effettiva e FPS osservati. Provare apertura, cambio sorgente, preview, registrazione simultanea con posa, rilascio e riapertura. Per i telefoni provare apertura QR via HTTPS, permesso negato, audio disabilitato, scadenza QR, revoca e interruzione Wi-Fi. Per IP e DirectShow provare disconnessione fisica e recupero. Usare fixture o riprese autorizzate di adulti.
