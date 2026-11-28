# Pipeline video locale

Lo Step 03 importa file MP4/MOV locali e produce frame RGB24 incrementali e proxy MP4. Il lettore è indipendente dalla stima di posa. Il codice vive in `video_processing/` e usa un ambiente Python isolato.

## Uso su Windows

Usare Python 3.12 a 64 bit e mettere FFprobe sul PATH. Per le fixture occorre anche FFmpeg con `libx264`. La prova HEVC genera un MOV con `libx265` quando disponibile. È possibile impostare `GYMVISION_FFPROBE` e `GYMVISION_FFMPEG` con i percorsi degli eseguibili per i test. Per la CLI il percorso di FFprobe è configurabile anche con `--ffprobe`.

```powershell
py -3.12 -m venv .runtime/video
$videoPython = '.runtime/video/Scripts/python.exe'
& $videoPython -m pip install -r video_processing/requirements.txt
& $videoPython -m unittest video_processing.test_video -v
& $videoPython -m video_processing probe .runtime/fixture.mov
& $videoPython -m video_processing proxy .runtime/fixture.mov .runtime/proxy.mp4 --max-edge 1280
```

I due comandi CLI stampano JSON. Il comando proxy include metadati della sorgente, riepilogo e mapping. Conservare il mapping assieme al proxy quando serve risalire alla sorgente. Le frazioni sono serializzate come stringhe. In Python, chiudere esplicitamente l'iteratore se si interrompe prima della fine, ad esempio con `contextlib.closing`. L'annullamento cooperativo usa una callback interrogata durante probe, checksum, decodifica e scrittura; la CLI gestisce Ctrl+C. La callback di avanzamento riceve numero di frame elaborati, tempo dal primo PTS e durata dichiarata, quando disponibile.

## Importazione e contratto

`VideoProbe` seleziona il flusso video predefinito o il primo flusso video senza copertine. FFprobe legge formato, codec, dimensioni, matrice di orientamento, time base, PTS iniziale, durata e conteggio dichiarato. Sono ammessi H.264 e HEVC se la build PyAV può decodificarli. L'import calcola SHA-256 a blocchi da 1 MiB e apre l'originale in sola lettura. Il digest identifica il video e funge anche da identificativo sorgente predefinito. Variazioni di identità, dimensione o mtime rilevate durante le operazioni producono un errore.

`VideoReader` decodifica il solo flusso selezionato e consegna i frame man mano che sono disponibili. PyAV espone PTS e time base del decoder insieme ai pixel. La tempistica VFR/CFR si osserva dagli intervalli effettivi. I frame contengono identificativi, indice da zero, coppia PTS/time base, microsecondi arrotondati, durata quando disponibile, dimensioni, immagine RGB24 compatta e trasformazione. Il riepilogo distingue cadenza uniforme, variabile o sconosciuta. [FFprobe](https://www.ffmpeg.org/ffprobe-all.html) · [Gestione del tempo in PyAV](https://pyav.basswood-io.com/docs/15.1/api/time.html)

`FrameNormalizer` applica una sola rotazione antioraria da 0°, 90°, 180° o 270° e riporta l'origine all'angolo superiore sinistro. Sono supportati pixel quadrati e risoluzione costante. Matrici specchiate o non ortogonali, risoluzione variabile, frame o pacchetti segnalati come corrotti, PTS mancanti o regressivi causano un errore. Gli scarti rilevabili dal conteggio dichiarato sono segnalati nel riepilogo. Gli intervalli più lunghi sono conservati e possono dipendere dalla cadenza VFR.

I limiti predefiniti sono 8 GiB, 2 ore, massimo 4096 pixel per lato e 4096 × 2160 pixel per frame. `VideoLimits` li rende configurabili. Durata e dimensioni sono controllate anche durante la lettura. Il probe usa un timeout di 30 secondi e apre soltanto file locali. I riferimenti MOV a media esterni sono disabilitati. Le risorse native vengono chiuse anche in caso di errore o annullamento.

## Proxy e mapping

`VideoWriter` crea un MP4 H.264, pixel `yuv420p`, video senza audio, intestazione in apertura con `faststart`. L'output ha dimensioni pari, con lato lungo fino al limite richiesto e scala registrata separatamente per ogni asse. Il proxy è scritto in un file temporaneo accanto alla destinazione e pubblicato con un collegamento sullo stesso volume. Serve un filesystem con supporto per hard link, come NTFS. Una destinazione già presente genera un errore.

- **Tempo.** `tempo_proxy = PTS_sorgente × time_base_sorgente − source_origin`, dove `source_origin` è il PTS del primo frame espresso in secondi razionali. La time base del proxy conserva i tempi rappresentabili esattamente. Gli intervalli VFR restano invariati e il fattore di velocità è 1. La durata dell'ultimo frame viene dal decoder o dall'ultimo intervallo reale disponibile, con fallback indicato nel mapping. Un singolo frame privo di durata genera un errore.
- **Spazio.** Da coordinate pixel del frame originale `(x, y)`, la rotazione 90° produce `(y, W−1−x)`, 180° produce `(W−1−x, H−1−y)`, 270° produce `(H−1−y, x)`. Applicare poi i rapporti fra larghezze e altezze orientate e proxy. Per centri pixel usare `(coordinata + 0,5) × scala − 0,5`.
- **Slow motion.** Viene preservata la timeline di presentazione esposta dal demuxer. Su MOV o frequenza dichiarata di almeno 60 fps compare `capture_or_slow_motion_edit_timeline_not_reconstructed`. Le eventuali modifiche di velocità conservate fuori dalla timeline riprodotta, per esempio in un progetto dell'app Foto, richiedono una sorgente che le includa esplicitamente.

## Verifiche

Su Windows con Python 3.12.10, PyAV 15.1.0, NumPy 1.26.4 e FFmpeg/FFprobe 7.1.1 sono passati 8 test video, incluso HEVC. Nella prova incrementale con 240 frame RGB24 da 320 × 240, l'RSS campionato dopo 10 frame è passato da 70074368 byte a un massimo di 70217728 byte, un incremento di 143360 byte. La misura riguarda il lettore su questa fixture.

I comandi `probe` e `proxy` sono stati eseguiti su un MOV sintetico ruotato. Microsoft Edge 158.0.4370.45 in modalità headless ha decodificato un frame del proxy, con dimensioni 32 × 48 e pixel RGB verificati tramite canvas. Sono passati anche i 7 test API, le regressioni PowerShell, la build Angular, i 7 smoke test pose e `pip check` dell'ambiente video.

Le fixture sono generate al volo in una directory temporanea e includono MP4 orizzontali, MOV verticali, rotazione a 90°, PTS variabili con origine positiva, contenitore troncato, payload alterato e HEVC. Le prove confrontano i PTS con FFprobe, verificano durata e numero dei frame del proxy, checksum, limiti e chiusura delle risorse. Restano aperte le prove con materiale iPhone slow motion reale e la compatibilità con ulteriori combinazioni di browser, codec e metadati.
