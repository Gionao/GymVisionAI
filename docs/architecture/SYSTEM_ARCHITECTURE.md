# Architettura

FastAPI e Angular girano nativamente su Windows e ascoltano su loopback. L'endpoint `GET /health` verifica il processo API. PostgreSQL è un servizio indipendente, verificato con healthcheck Compose, e in questo step l'API non apre connessioni al DB. Il volume e la rete appartengono al progetto Compose `gymvision-ai`. Le porte predefinite sono 8765, 4271 e 55432.

La configurazione di sviluppo usa `.env`. Il controllo preventivo legge la stessa porta usata da API, web o Compose. Gli script Docker operano tramite una named pipe locale. L'healthcheck PostgreSQL usa TCP per attendere il server che accetta connessioni dopo l'inizializzazione. L'API emette log JSON con data UTC, livello, logger e messaggio e include il traceback in caso di eccezione registrata. La scelta del backend di inferenza, i contratti dei dati e le migrazioni verranno valutati negli step pertinenti.

Consultare [ADR-0001](../decisions/ADR-0001-architecture.md).
