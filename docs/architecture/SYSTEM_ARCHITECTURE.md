# Architettura

FastAPI e Angular girano nativamente su Windows e ascoltano su loopback. L'endpoint `GET /health` verifica il processo API. PostgreSQL è un servizio indipendente, verificato con healthcheck Compose, e in questo step l'API non apre connessioni al DB. Il volume e la rete appartengono al progetto Compose `gymvision-ai`. Le porte predefinite sono 8765, 4271 e 55432.

La configurazione di sviluppo usa `.env`. L'API emette log JSON con data UTC, livello, logger e messaggio. La scelta del backend di inferenza, i contratti dei dati e le migrazioni verranno valutati negli step pertinenti.

Consultare [ADR-0001](../decisions/ADR-0001-architecture.md).
