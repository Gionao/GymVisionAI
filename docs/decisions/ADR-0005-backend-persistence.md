# ADR-0005 · Persistere metadati e coda in PostgreSQL

Stato: adottato per lo Step 05.

PostgreSQL gestisce entità, consensi, stati della coda, run e audit. SQLAlchemy Core definisce la revisione iniziale con UUID, UTC e FK composte per organizzazione. Alembic governa l'evoluzione dello schema. I media usano file locali a chiave generata e checksum, con Parquet per i landmark.

Il worker è un processo locale a slot singolo con advisory lock, heartbeat e lease. Il checkout del lavoro è transazionale e l'inferenza avviene in un processo Python isolato. Dopo un arresto, il nuovo titolare del lock marca i tentativi rimasti aperti e l'API consente di accodarli di nuovo. L'API espone soltanto la modalità loopback. [Schema e contratti](../architecture/BACKEND_PERSISTENCE.md)
