# ADR-0007 · Dashboard Angular con accesso locale ai servizi

## Contesto

Lo Step 07 deve integrare l'API FastAPI e il processo di cattura Windows già presenti. Il canale mobile WebRTC ha un listener HTTPS distinto, con abilitazione esplicita sulla LAN.

## Decisione

Servire la dashboard Angular su loopback. Usare URL relativi tramite proxy per API e cattura, conservando i controlli di origine e la separazione dei processi. Riutilizzare la pagina mobile HTTPS dello Step 06 per il pairing. Mantenere il client tipizzato sui contratti delle risposte usate dalla UI. La posizione della coda persistente resta nel backend. La UI interroga lo stato finché il job è attivo.

L'archivio espone una proiezione consentita delle sessioni live. L'attrezzo è un campo facoltativo nella configurazione JSON dell'analisi. L'omissione del campo conserva la firma delle richieste precedenti e non richiede migrazione.

Le letture periodiche live hanno una durata limitata per consentire al frontend di segnalare un servizio che non risponde e riprendere il polling.

## Conseguenze

Il web e le due API possono essere avviati e verificati separatamente su Windows. Il build statico richiede un server locale che riproduca route SPA e proxy. Le prove locali di posa continuano su CPU. Il benchmark della dashboard riporta misure storiche con provenienza e condizioni dichiarate.
