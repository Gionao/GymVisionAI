# Regole di lavoro GymVision AI

- Leggere il prompt dello step, il riferimento tecnico, gli ADR e [lo stato](docs/PROJECT_STATUS.md). Registrare le fonti mancanti.
- Verificare Git e il working tree. Preservare il lavoro presente. Per gli step 02–10 partire da `develop` sincronizzato e verificare l'integrazione dello step precedente.
- Lavorare sul feature branch dello step. Usare inglese nel codice e italiano per UI e documentazione. Fermarsi al perimetro dello step corrente.
- Mantenere esecuzione Windows nativa, bind su loopback e PostgreSQL con un progetto Compose dedicato. Evitare accessi, cambi o arresti al gestionale ASD. Usare CPU finché il calcolo GPU non è verificato.
- Usare fixture sintetiche o materiale autorizzato di adulti. Escludere da Git materiali reali, dati personali, credenziali e pesi. Registrare i test effettivi, gli impedimenti e le metriche realmente osservate.
- Aggiornare stato, changelog, ADR e documentazione tecnica. Creare commit atomici, pubblicare il feature branch quando autorizzato e proporre PR verso `develop`. Il merge richiede approvazione e verifiche obbligatorie verdi. Il push su `main` richiede autorizzazione.
