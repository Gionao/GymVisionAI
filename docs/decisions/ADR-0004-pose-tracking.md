# ADR-0004 · Tracking temporaneo e output sincronizzati

Stato: adottato per lo Step 04.

Il tracking usa la continuità della geometria corporea, la ROI manuale e la sospensione persistente in caso di ambiguità. Pose Landmarker espone fino a due candidati per segnalare la presenza di più soggetti. Con Holistic Solutions, Pose Lite fornisce la stessa verifica prima di accettare i landmark. L'ID è un UUID temporaneo che cambia al reset.

L'output Parquet contiene una riga per frame. I landmark grezzi, i campi smussati e le ipotesi di qualità hanno provenienza esplicita. L'overlay passa per il writer video esistente, che preserva gli intervalli dei PTS. Parquet, overlay e mapping vengono pubblicati come un unico risultato locale a elaborazione conclusa. [Contratto e comandi](../architecture/POSE_TRACKING.md)
