# GymVision AI

Monorepo Windows per la ricerca sulla ginnastica artistica GAM e GAF. Il bootstrap fornisce una base FastAPI, una pagina Angular essenziale e PostgreSQL locale in Docker.

```powershell
.\scripts\doctor.ps1
.\scripts\setup.ps1
.\scripts\test.ps1
.\scripts\start.ps1 -Service db
```

Avviare API e web in due terminali con `.\scripts\start.ps1 -Service api` e `.\scripts\start.ps1 -Service web`. Le porte predefinite sono 8765 per `/health` e 4271 per la pagina. Entrambi i servizi ascoltano su `127.0.0.1`. Usare Ctrl+C nei terminali dei servizi e `.\scripts\stop.ps1` per fermare PostgreSQL.

Consultare [installazione](docs/DEVELOPMENT_SETUP.md), [architettura](docs/architecture/SYSTEM_ARCHITECTURE.md) e [stato delle verifiche](docs/PROJECT_STATUS.md).

Per ispezionare MP4/MOV e generare un proxy, consultare i comandi della [pipeline video](docs/architecture/VIDEO_PIPELINE.md).

Per elaborare un filmato con stima pose, tracking, Parquet e overlay, consultare la [pipeline pose](docs/architecture/POSE_TRACKING.md).

Per migrare PostgreSQL e usare API v1, coda e worker, consultare [backend e persistenza](docs/architecture/BACKEND_PERSISTENCE.md).
