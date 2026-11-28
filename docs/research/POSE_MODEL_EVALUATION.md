# Valutazione preliminare dei modelli pose

Prove del 28 novembre 2026 su Windows nativo. La base è il merge dello Step 01 in `develop` (`ce926f8`). Sono stati consultati il prompt locale dello Step 02, l'ADR del bootstrap e il PDF tecnico di 23 pagine con SHA-256 corrispondente al registro dei riferimenti.

## Ambiente e metodo

Python 3.12.10 a 64 bit, Intel Core i7-12700H, NVIDIA GeForce RTX 4060 Laptop GPU, driver 621.40 e VRAM totale 8188 MiB rilevata da `nvidia-smi`. MediaPipe 0.10.21 usa il delegate XNNPACK su CPU. I comandi di installazione, smoke e benchmark sono nel [README del nucleo AI](../../ai/README.md).

Il benchmark dei modelli usa processi distinti, frame RGB8 da 640 × 480 generati nel codice, tre inferenze di riscaldamento e 30 chiamate per fixture. Il tempo include adattamento, inferenza e conversione dei landmark. Il picco RSS campionato include l'intero processo Python. Le prove girano sul PC di sviluppo, senza controllo dell'attività di sistema. Il confronto misura latenza e memoria su questi soli input.

| Modello e profilo | Frame vuoto p50 / p95 (ms) | Illustrazione p50 / p95 (ms) | Max RSS campionato (byte) | Landmark osservati sull'illustrazione |
| --- | ---: | ---: | ---: | --- |
| Pose Lite · body | 39,418 / 50,246 | 76,587 / 88,992 | 201555968 | 33 pose |
| Pose Full · body | 38,341 / 51,284 | 93,041 / 120,222 | 222552064 | 33 pose |
| Holistic Solutions · high_detail | 40,003 / 49,653 | 106,834 / 145,185 | 327184384 | 33 pose, 468 viso |

Tutti e tre hanno restituito un risultato vuoto sul frame uniforme. Holistic `wholebody` ha restituito 33 punti pose in uno smoke di tre iterazioni. Le mani non sono state rilevate sull'illustrazione e il test verifica la loro topologia e l'omissione dei gruppi mancanti. I log MediaPipe hanno riportato feedback tensor disabilitati e un avviso sulla proiezione `NORM_RECT`. Non sono disponibili misure di accuratezza ginnica, robustezza a occlusioni o inversioni, tracking o prestazioni video sostenute.

## Prove dei runtime

Il controllo PyTorch verifica il device tensoriale e sincronizza CUDA prima di fermare il timer. ONNX Runtime controlla separatamente la lista di provider disponibili e il provider del nodo `MatMul` tramite il profilo di esecuzione. Le prove usano matrici sintetiche 512 × 512, verificano il risultato e riportano la mediana di 20 esecuzioni. ONNX include le copie del percorso usato da `session.run` da e verso la CPU. Il campione VRAM di `nvidia-smi` riguarda l'intero dispositivo. Il contatore PyTorch misura il picco allocato dal suo allocator. La VRAM del singolo processo ONNX non è misurata da questo probe.

| Runtime | CPU p50 (ms) | CUDA p50 (ms) | Verifica effettiva |
| --- | ---: | ---: | --- |
| PyTorch 2.7.1+cu128, build CUDA 12.8 | 1,168 | 0,059 | Tensor sul device CUDA, picco allocator 11665408 byte |
| ONNX Runtime 1.22.0, ONNX 1.18.0 | 4,021 | 0,572 | `CPUExecutionProvider` e `CUDAExecutionProvider` confermati nel profilo del nodo nelle rispettive prove |

Il campione VRAM globale all'avvio del probe è stato di 481 MiB per la prova CPU e 474 MiB per quella CUDA. ONNX Runtime elencava anche TensorRT, per cui non è stata eseguita una prova.

Il benchmark di posa ha richiesto GPU per Pose Lite una volta consentito il fallback. Il risultato ha dichiarato `requested_device=gpu`, `effective_device=cpu` e il motivo. La policy senza fallback è coperta dai test. Il calcolo CUDA dei workload diagnostici e il supporto GPU degli adapter pose sono verifiche distinte. Latenza e VRAM di inferenza pose su GPU restano da misurare.

La prova CUDA ONNX ha usato le DLL compatibili della wheel PyTorch, importata prima del probe ONNX. [Requisiti CUDA Execution Provider](https://onnxruntime.ai/docs/execution-providers/CUDA-ExecutionProvider.html)

## Confronto provvisorio

- **MediaPipe Pose Landmarker Lite e Full** coprono `body` con 33 punti, inclusi talloni e punte dei piedi. Lite è la baseline provvisoria per il costo osservato sull'illustrazione. Full offre il confronto nella stessa famiglia. I bundle `float16/1` provengono dagli URL pubblicati dal fornitore e vengono verificati con SHA-256 prima di caricarli. [Google AI Edge](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker)
- **Holistic** copre corpo, piedi e mani, con geometria del viso esposta nel profilo `high_detail`. La variante Tasks 0.10.21 ha interrotto il processo sul fixture sintetico con `Check failed: holder_ != nullptr The packet is empty`. L'adapter usa la variante Solutions inclusa nella wheel ufficiale e verifica il grafo e gli asset richiesti. [Holistic Tasks](https://developers.google.com/edge/mediapipe/solutions/vision/holistic_landmarker) · [Holistic Solutions](https://chuoling.github.io/mediapipe/solutions/holistic.html)
- **RTMW WholeBody** è il prossimo candidato di confronto per i 133 punti COCO WholeBody. RTMLib consente di valutare il percorso ONNX in un ambiente isolato, con verifica separata del detector e del modello pose. [RTMW](https://arxiv.org/abs/2407.08634) · [RTMLib](https://github.com/Tau-J/rtmlib)
- **DWPose** usa distillazione a due stadi e offre un percorso ONNX. È un candidato secondario da valutare con lo stesso protocollo e checkpoint verificato. [Repository DWPose](https://github.com/IDEA-Research/DWPose)
- **ViTPose / ViTPose++** offre un riferimento basato su transformer. Il percorso upstream PyTorch/MMCV richiede una prova separata di compatibilità Windows. [Repository ViTPose](https://github.com/ViTAE-Transformer/ViTPose)

La selezione resta provvisoria fino al benchmark ginnico. RTMW, DWPose e ViTPose sono stati esaminati su documentazione upstream, senza esecuzione locale. Il [registro](../../ai/model_registry.json) riporta la licenza del codice, le informazioni disponibili sui pesi e sui dati e il digest degli artefatti selezionati. Versioni e digest assenti indicano che il checkpoint candidato deve ancora essere scelto. I termini specifici dei pesi e del training MediaPipe restano da confermare prima della redistribuzione. [Licenza codice MediaPipe](https://github.com/google-ai-edge/mediapipe/blob/master/LICENSE)

## Verifiche di regressione

`python -m unittest ai.test_pose -v` ha passato sette test, inclusi ciclo di vita, fallback, digest errato, topologia e inferenza sui due fixture. Il download da una directory vuota ha verificato entrambi i digest. `pip check` e `compileall -q ai` sono riusciti. `scripts/test.ps1` ha passato sette test API, le regressioni PowerShell con CLI Docker simulata e la build Angular. Nessun servizio database locale è stato avviato per questa valutazione.
