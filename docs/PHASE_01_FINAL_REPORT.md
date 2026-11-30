# Fase 01 · Rapporto finale del candidato v0.1.0-rc.1

La base del candidato è `develop` dopo il merge `43a99f1` della PR #11. La storia first-parent include gli step 01–09 e la revisione dello Step 08. L'audit usa AGENTS, il PDF tecnico di 23 pagine con SHA-256 verificato, il prompt della Fase 01, gli ADR e lo stato progetto. Il protocollo Knowledge Base specifico per i benchmark resta indisponibile, come registrato nello Step 09.

Il candidato comprende ingest MP4/MOV, pose e tracking CPU, registrazione live selettiva, dashboard, replay PTS, export, catalogo dataset e benchmark sintetici. Nessuna funzione di giudizio tecnico, scoring FIG, riconoscimento facciale o delle emozioni. I landmark facciali sono coordinate del modello con export disattivato per impostazione predefinita.

L'audit ha corretto la configurazione da installazione pulita, aggiunto avvio esplicito delle migrazioni e del live locale, reso ripetibili i test isolati e il benchmark e rimosso query e identificativi dal log di accesso HTTP. I log di accesso usano metodo, route parametrica e status. Il runtime della posa e cattura resta distinto dall'API. Setup e benchmark riusano i requisiti esistenti. I processi reali vengono eseguiti su Windows, con PostgreSQL nel solo progetto Compose GymVision o in un progetto effimero con nome e porte propri.

## Audit privacy, sicurezza e dipendenze

- API, web, PostgreSQL e controllo live si legano a loopback. Il servizio mobile è l'unica eccezione LAN esplicita. Usa subnet privata, TLS, token breve monouso, limiti della richiesta e revoca. Il flusso presuppone una LAN autorizzata.
- I controlli automatici coprono origin e host per REST e WebSocket, limiti e nomi upload, accesso al media, consenso, revoca, media del dataset e filtro dei landmark facciali. Revoca e cancellazione fisica delle copie sono operazioni distinte.
- Il setup genera la password solo alla prima inizializzazione e conserva il file locale. Video, dati personali, certificati, pesi e output locali sono esclusi dai file del candidato. L'audit Git controlla formati, dimensioni e pattern di segreti. Non costituisce una certificazione del contenuto.
- L'audit Python ha motivato il pin di pip 26.2.2 con hash e il passaggio a PyArrow 23.0.1. Protobuf resta nel range richiesto da MediaPipe 0.10.21. L'advisory `PYSEC-2026-1805` è un gate aperto per la distribuzione. L'audit npm di produzione e quello del lock API non hanno segnalato vulnerabilità. L'audit npm completo indica 16 voci moderate nel tooling di sviluppo.
- La licenza Apache 2.0 del codice MediaPipe e le condizioni dei pesi sono elementi distinti. Manca una conferma per la redistribuzione dei pesi. Il registro e il downloader verificano le impronte senza includere i pesi nell'archivio. La distribuzione di binari FFmpeg richiede verifica delle opzioni e degli obblighi applicabili. Il repository non contiene una licenza redistributiva propria approvata. [Licenza MediaPipe](https://github.com/google-ai-edge/mediapipe/blob/master/LICENSE) · [Licenza FFmpeg](https://ffmpeg.org/legal.html)

**Esito**. Candidato sorgente per revisione interna. La promozione è sospesa finché i gate rimanenti non sono risolti. [Test](TEST_REPORT.md) · [Limiti](KNOWN_LIMITATIONS.md) · [Checklist](RELEASE_CHECKLIST.md)
