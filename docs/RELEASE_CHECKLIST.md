# Gate release · v0.1.0-rc.1

## Pronto per revisione interna

- [x] Integrazione step 01–09 verificata sulla storia di `develop`.
- [x] Setup, guide, manifest dei limiti e report di audit documentati.
- [x] Candidato senza pesi, media, certificati o configurazioni locali incorporati.

## Prima della promozione

- [ ] CI obbligatoria verde sul branch Step 10 e approvazione del merge verso `develop`.
- [ ] Inventario e lock completo delle dipendenze transitive del runtime per la distribuzione.
- [ ] Decisione registrata sul runtime con Protobuf vulnerabile e nuova verifica delle dipendenze.
- [ ] Approvazione delle condizioni di distribuzione del progetto, dei binari e dei pesi. Il candidato sorgente non include binari o pesi.
- [ ] Ripetere le prove webcam e iPhone con il candidato. Provare HTTP MPEG-TS con camera IP fisica. Decidere formalmente il perimetro per RTSP e altra compatibilità mancante.
- [ ] Approvazione separata per integrare `main`, creare il tag e pubblicare la release.

La disponibilità di un archivio sorgente locale non promuove il candidato. [Rapporto finale](PHASE_01_FINAL_REPORT.md)
