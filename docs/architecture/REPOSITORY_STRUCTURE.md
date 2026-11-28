# Struttura del repository

| Percorso | Ruolo |
| --- | --- |
| `apps/api` | FastAPI, configurazione, log, test e dipendenze Python |
| `apps/web` | Angular, TypeScript e lockfile npm |
| `ai` | Destinazione del nucleo AI, degli adattatori, dei benchmark e dei relativi test |
| `packages/contracts` | Destinazione dei contratti condivisi e versionati |
| `datasets` | Schemi e manifesti sintetici |
| `storage/{raw,processed,exports,models}` | Percorsi operativi locali ignorati da Git, da creare quando servono |
| `infrastructure/docker` | Documentazione dell'isolamento Docker |
| `scripts` | Comandi PowerShell per sviluppo locale |
| `tests/fixtures` | Fixture sintetiche condivise quando necessarie |
| `docs` | Architettura, ricerca, esperimenti, privacy, ADR e riferimenti |

Il file `docker-compose.yml` è alla radice. Le directory applicative vengono popolate quando il relativo step introduce codice effettivo.
