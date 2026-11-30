# Protocollo benchmark posa

La baseline specifica della Knowledge Base non è risultata accessibile nei riferimenti locali né è stata fornita come pagina collegata. Il riferimento disponibile è il PDF tecnico preliminare del 27 novembre 2026, insieme alla valutazione Step 02 e al prompt Step 09. [Decisioni e adattamenti](../decisions/ADR-0009-datasets-benchmarks.md)

## Riproduzione

Usare l'ambiente Windows della posa con i requisiti di tracking e i modelli locali verificati. Eseguire un processo per modello, un modello alla volta, con lo stesso host e la stessa configurazione di campionamento.

```powershell
$py = '.runtime/tracking/Scripts/python.exe'
& $py -m ai.scientific_benchmark mediapipe-pose-lite --model-file .runtime/pose-models/pose_landmarker_lite.task --experiment step09-synthetic-v1 --output .runtime/lite.json
& $py -m ai.scientific_benchmark mediapipe-pose-full --model-file .runtime/pose-models/pose_landmarker_full.task --experiment step09-synthetic-v1 --output .runtime/full.json
& $py -m ai.scientific_benchmark mediapipe-holistic-legacy --profile high_detail --experiment step09-synthetic-v1 --output .runtime/holistic.json
```

La versione 1 usa quattro fixture RGB a 640 × 480, checksum SHA-256, 3 warm-up e 15 iterazioni per fixture. I profili Lite e Full sono `body`. Holistic usa `high_detail`. Per ciascuna fixture il timer misura l'adapter di inferenza. Una seconda prova misura apertura, decodifica, conversione RGB e inferenza su 60 frame H.264, senza cattura, tracking o interfaccia. Il report conserva anche i soli secondi di inferenza nella prova video. La durata totale comprende setup, inferenza, preparazione video e rilascio. RSS è il massimo campionato nel ciclo di inferenza. La percentuale CPU del processo ha come base un core logico. Energia, VRAM, uso GPU e drop camera restano nulli senza strumenti o condizioni di misura appropriati.

## Qualità

Il sottoinsieme comune contiene 12 landmark, con copertura dei componenti aggiuntivi separata. Il runner registra la disponibilità di coordinate finite nell'ultima inferenza della fixture. La confidenza nativa non misura l'accuratezza. Il record confronta anche fixture vuota, invertita e con occlusione artificiale. Con `--reference` è possibile passare JSON con `corpus` identico a quello dell'esperimento e `fixtures` per nome. Ogni riferimento contiene `scale_px` positiva e `points` con indice e coppia di coordinate orientate; le coordinate visibili devono essere finite e interne al frame. Usare `null` per punti fuori quadro o esclusi. `--pck-threshold` dichiara la soglia relativa alla scala. Un punto annotato ma assente conta come mancato nel denominatore PCK. Media dell'errore pixel e normalizzato usa soltanto corrispondenze e riporta la loro numerosità.

Senza annotazioni l'accuratezza resta non misurata. OKS richiede scala e sigma validati per il sottoinsieme e rimane non misurato. Jitter, perdite, reset e scambi destra/sinistra richiedono sequenze dedicate. Il benchmark attuale non esercita il tracker e non stima quei valori. Il confronto diagnostico temporale resta un protocollo per esperimenti futuri.
