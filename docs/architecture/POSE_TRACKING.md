# Pipeline pose, tracking e qualità

Lo Step 04 collega il lettore video al contratto `PoseEstimator`. Pose Landmarker Lite e Full elaborano il profilo `body`. Holistic Solutions supporta `wholebody` e `high_detail`. Per Holistic, un detector Pose Lite verifica preventivamente quanti candidati sono visibili nella ROI e la sua bbox viene confrontata con quella risultante da Holistic. Gli adapter verificati girano su CPU e riportano l'eventuale fallback richiesto. [Valutazione dei modelli](../research/POSE_MODEL_EVALUATION.md)

## Comando Windows

Usare Python 3.12 e FFprobe sul PATH oppure indicarne il percorso con `--ffprobe`. Conservare input e risultati di lavoro sotto `.runtime` o in una directory dedicata fuori da Git.

```powershell
py -3.12 -m venv .runtime/tracking
$trackingPython = '.runtime/tracking/Scripts/python.exe'
& $trackingPython -m pip install -r pose_tracking/requirements.txt
& $trackingPython -m ai.download_pose_models
& $trackingPython -m pose_tracking .runtime/fixture.mov .runtime/pose-run --model full --roi 0.15 0 0.85 1 --reset-frame 6 --smoothing-alpha 0.4 --max-edge 320 --confidence
& $trackingPython -m unittest pose_tracking.test_pose_tracking ai.test_pose video_processing.test_video -v
```

La destinazione deve essere una directory nuova. Il comando pubblica insieme `landmarks.parquet`, `overlay.mp4` e `mapping.json` al completamento. La generazione usa una directory temporanea sullo stesso filesystem. Sono disponibili `--model lite|full|holistic`, `--profile body|wholebody|high_detail` secondo modello e `--device gpu --allow-cpu-fallback` per dichiarare una richiesta GPU e accettare CPU. `--help` elenca le opzioni. Le fixture di test sono generate in memoria e in directory temporanee.

## Associazione temporanea

La ROI manuale è un rettangolo statico normalizzato nel frame orientato, con coordinate sinistra, alto, destra, basso. Se il detector restituisce due candidati nella ROI, il tracker sospende l'emissione delle coordinate. Per Holistic, una differenza significativa tra le bbox del detector e dell'adapter sospende la traccia. L'associazione usa soltanto la geometria del corpo. La bbox deriva dai punti corporei utilizzabili secondo i punteggi nativi disponibili, con almeno tre ancoraggi fra spalle e anche.

Con un solo candidato la traccia continua entro le soglie geometriche di centro e scala. Una posa indisponibile porta a `lost`; un ritorno coerente entro 500 ms di default può recuperare l'ID. Un ritorno dopo un intervallo maggiore o un salto geometrico sospende il tracking. La sospensione resta attiva fino al reset manuale. Con `--reset-frame N` ripetibile si rivaluta la scena a quell'indice e il prossimo candidato accettato riceve un nuovo UUID. La continuità di due persone sovrapposte o non distinte dal detector resta incerta. Il volto è utilizzato soltanto come geometria in output.

## Formato e coordinate

Il Parquet ha una riga per frame, anche in assenza di posa. Include ID video e sorgente, indice, PTS e time base originali, timestamp in microsecondi, PTS overlay, modello/versione, schema, stato ed evento della traccia, bbox normalizzata e liste strutturate di landmark e segnali di qualità. I metadati `gymvision.pose` registrano configurazione, runtime, modello, scout, ROI, unità, schema e connessioni. Lo schema ha un identificativo derivato dalla sua topologia. Le mappature fra profili MediaPipe sono limitate ai nomi corpo BlazePose equivalenti. [Documentazione ParquetWriter](https://arrow.apache.org/docs/20.0/python/generated/pyarrow.parquet.ParquetWriter.html)

Le coordinate `x/y` sono riferite al frame orientato normalizzato, anche quando oltrepassano il bordo. La ROI è riportata in pixel del frame orientato e la rotazione inversa fornisce `original_x/y` in coordinate pixel continue con origine sul bordo. La trasformazione è conservata per riga. `z` rimane nella scala relativa originaria del modello sul crop. Le colonne `visibility` e `presence` conservano i valori nativi disponibili, privi di calibrazione di accuratezza.

Ogni punto ha stato e provenienza. Il modello produce punti `observed`; un gruppo assente o una posa indisponibile danno `missing`. Coordinate invalide o trattenute dal tracker danno `unknown`. Il contratto prevede anche `occluded` e `interpolated`. Questa implementazione registra l'occlusione come ipotesi di qualità e lascia i gap senza coordinate. Lo smoothing EMA opzionale salvaguarda le coordinate grezze e aggiunge `smoothed_x/y` solo sulle osservazioni. Perdita, sospensione e reset interrompono la continuità del filtro.

## Qualità e overlay

I segnali misurati includono assenza di uno scheletro utilizzabile, punteggi nativi bassi, punti fuori frame, più candidati rilevati e varianza del Laplaciano su una versione ridotta del frame. Blur, ritaglio, occlusione, jitter, scambio sinistra/destra e possibile cambio di soggetto sono etichettati come euristiche. Movimento rapido, inversioni e occlusioni possono influenzare le euristiche.

L'overlay usa le stesse righe Parquet e la stessa timeline del writer video. `overlay_pts × overlay_time_base` coincide con il tempo sorgente meno `source_origin`. Il mapping registra dimensioni e rotazione e consente di riportare l'overlay allo spazio originale. Scheletro, punti, mani, piedi, viso, bbox, visibilità e ID traccia si possono attivare o disattivare. Il viso e i punteggi sono nascosti nell'overlay predefinito. [Mapping del writer](VIDEO_PIPELINE.md)

## Verifiche

Prove su Windows nativo il 28 novembre 2026 con Python 3.12.10, MediaPipe 0.10.21, PyAV 15.1.0, OpenCV 4.11.0, PyArrow 20.0.0 e FFmpeg/FFprobe 7.1.1. Verificati il prompt, gli ADR e il PDF tecnico di 23 pagine tramite il digest registrato.

Sei test di tracking e pipeline hanno verificato coordinate, stati, provenienza, qualità, smoothing e annullamento. Il filmato VFR sintetico ha prodotto 7 righe Parquet, 7 frame overlay e un'origine sorgente di 1 s. Pose Lite ha registrato perdita, recupero, sospensione e cambio ID al reset. Con due figure sintetiche il detector ha restituito due candidati; la ROI sulla metà sinistra ne ha isolato uno. Holistic ha esportato 468 coordinate geometriche del viso nel primo frame del fixture. La CLI con Pose Full e ROI ha generato un overlay 320 × 240 da 7 frame.

Sono passati anche i 7 test pose, gli 8 test video, i 7 test API, le regressioni PowerShell, la build Angular e `pip check`. Le prove usano solo fixture sintetiche. Restano da misurare la robustezza con filmati ginnici autorizzati, le sovrapposizioni complesse e l'inferenza pose su GPU.
