# ADR-0002 · Contratto pose e runtime Windows

Stato: adottato per la valutazione preliminare dello Step 02.

Il nucleo definisce `PoseEstimator` e un frame RGB8 indipendenti dai runtime. La topologia identifica gruppi e connessioni tramite indici. Ogni risultato include soltanto i gruppi restituiti dal modello. `x` e `y` sono normalizzati rispetto al frame, con origine in alto a sinistra, e possono uscire dall'intervallo unitario. La `z` monocamera è relativa al modello e priva di calibrazione metrica. La confidenza è la visibilità nativa della posa, quando disponibile. La presenza è un campo distinto.

Pose Landmarker è la baseline CPU `body`. Holistic Solutions copre `wholebody` con corpo, piedi e mani e aggiunge geometria facciale in `high_detail`. Gli adapter usano inferenza statica su un'immagine per chiamata. Il contratto distingue device richiesto, device effettivo e motivo del fallback. Il fallback da GPU a CPU richiede configurazione esplicita.

Gli ambienti d'inferenza restano separati dall'API. La diagnostica verifica il calcolo CUDA indipendentemente dall'adapter. L'abilitazione GPU per un modello richiede una prova del suo effettivo utilizzo. La decisione comparativa tra modelli resta aperta fino a misure su dati ginnici autorizzati. [Valutazione preliminare](../research/POSE_MODEL_EVALUATION.md)
