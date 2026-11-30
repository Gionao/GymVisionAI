# ADR-0010 · Candidato locale e gate di promozione

La consegna dello Step 10 è un archivio sorgente candidato per revisione, generato dal tree Git. Un setup esplicito installa i runtime negli ambienti isolati. Le integrazioni Windows usano un progetto Compose effimero e avviano solo processi GymVision. L'audit separa le evidenze storiche dalle prove di release. Il log API conserva la route parametrica e omette query e valori dei parametri.

La suite usa il template Compose, i pesi verificati del progetto, un limite upload esplicito e il ripristino delle variabili del chiamante.

Una CI verde è richiesta per integrare lo step. La promozione pubblica richiede inoltre evidenza hardware concordata, decisioni sulle dipendenze e licenze e autorizzazione separata. [Gate](../RELEASE_CHECKLIST.md)
