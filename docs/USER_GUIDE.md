# Guida utente Fase 01

Usare Windows nativo, Python 3.12, Node 22, Docker Desktop con Compose e FFmpeg/FFprobe nel PATH. Dalla radice del repository, con PowerShell:

```powershell
.\scripts\doctor.ps1
.\scripts\setup.ps1 -WithRuntime
.\scripts\start.ps1 -Service db
.\scripts\start.ps1 -Service migrate
```

Avviare poi i seguenti comandi in terminali distinti:

```powershell
.\scripts\start.ps1 -Service api
.\scripts\start.ps1 -Service worker
.\scripts\start.ps1 -Service web
.\scripts\start.ps1 -Service live
```

Aprire `http://127.0.0.1:4271`. Con configurazione personalizzata usare la porta dichiarata. La Dashboard verifica la disponibilità del database. Il catalogo richiede un atleta adulto di test e un consenso analisi attivo. Per registrare atleta, consenso e camera usare i contratti API locali. [API e worker](architecture/BACKEND_PERSISTENCE.md)

- **Nuova analisi**. Selezionare MP4/MOV, atleta e modello. Seguire trasferimento e stato della coda. Il job può essere annullato.
- **Archivio**. Aprire un risultato completato, scegliere il run e usare frame-step, confronto, overlay e download. [Player](architecture/VIDEO_REPLAY_EXPORTS.md)
- **Live Studio**. Provare prima la sorgente sintetica. Per una camera reale registrare inventario e consenso. Telefonia e IP richiedono la configurazione esplicita dal terminale e il controllo rimane su loopback. [Cattura e pairing](architecture/LIVE_CAPTURE.md)
- **Dataset**. Classificare filmati autorizzati e registrare una nuova versione. Verificare le copie in caso di revoca. [Dataset](research/DATASET_PROTOCOL.md)
- **Benchmark**. Consultare report sintetici e limiti. `.\scripts\benchmark.ps1` scrive una nuova prova in `.runtime/benchmarks`. [Protocollo](research/BENCHMARK_PROTOCOL.md)

Chiudere API, worker, web e live dal terminale dedicato. Usare `.\scripts\stop.ps1` per arrestare solo PostgreSQL GymVision e conservare il volume.
