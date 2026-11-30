# Step 07 · Dashboard Angular

Base `develop`, dopo l'integrazione dello Step 06 via PR #6.

- Dashboard e impostazioni collegate alla salute, alla diagnostica e al catalogo dei servizi locali.
- Upload MP4/MOV, metadato attrezzo, stato e annullamento della coda.
- Live Studio con sorgenti reali configurate, anteprima, registrazione, posa CPU e QR per la pagina mobile HTTPS.
- Archivio con risultati effettivi e sessioni soggette al consenso. Catalogo dataset dichiarato indisponibile e benchmark storico attribuito.
- Route lazy, tema e navigazione da tastiera. Verifiche unit, Playwright e integrazione backend.

Revisione qualità su Windows con PostgreSQL isolato. 49 test Python e 11 subtest, 3 test unitari e 4 scenari Playwright superati. Incluso il recupero dopo un timeout di Live Studio. La prova del pairing da telefono fisico dalla nuova UI resta aperta.

[Avvio, limiti e verifiche](architecture/ANGULAR_DASHBOARD.md) · [Stato](PROJECT_STATUS.md)
