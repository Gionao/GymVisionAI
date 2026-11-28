# PR proposta · Fase 01 / Step 01

- Base `develop`
- Branch `feature/01-project-bootstrap`
- Titolo **Fase 01 · Bootstrap GymVision AI**

Introduce FastAPI e Angular su Windows, PostgreSQL isolato in Compose, lockfile, script PowerShell, CI iniziale e documentazione. L'endpoint di salute e la pagina iniziale definiscono l'ambiente minimo di verifica. Le verifiche locali e i controlli ancora aperti sono in [PROJECT_STATUS.md](PROJECT_STATUS.md).

La revisione aggiunge controlli sulla configurazione risolta delle porte, sul daemon Docker locale, sulla readiness TCP del DB e sui traceback nei log JSON. Le prove PowerShell isolano le chiamate Compose con una CLI simulata esclusivamente nei test.

Prima del merge, verificare i job Windows e PostgreSQL e ottenere l'approvazione.
