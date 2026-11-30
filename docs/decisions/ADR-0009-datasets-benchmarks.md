# ADR-0009 · Versioni dataset e prove sintetiche attribuite

Le versioni dataset sono snapshot immutabili del catalogo locale, con hash canonico e riferimenti al consenso. Teniamo distinti consenso per analisi e attestazione per training. Gli export per annotazione puntano alla versione e riusano i controlli di accesso e revoca. Registriamo la verifica di cancellazione delle copie come evento dell'operatore. La cancellazione fisica resta un'azione separata e autorizzata. Il downgrade di `0004_dataset_versions` rimuove catalogo, manifest e registro delle revoche training di questa revisione.

Per PCK una coordinata dichiarata visibile deve essere numerica, finita e interna al frame orientato. Un punto fuori quadro va escluso nella ground truth.

La baseline Knowledge Base non era disponibile. Il PDF tecnico e la valutazione Step 02 stabiliscono il contesto. Il confronto Step 09 fissa fixture e warm-up, separa il tempo dell'adapter dalla prova video e riporta separatamente la copertura dei componenti. I record JSON versionati sono generati dalla CLI, mostrati in UI e tracciati soltanto per corpus sintetici. Le annotazioni valide sono un prerequisito per le metriche di accuratezza.
