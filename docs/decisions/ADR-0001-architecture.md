# ADR-0001 · Monorepo locale su Windows

Stato: accettato per il bootstrap del 28 novembre 2026.

## Contesto

GymVision AI è indipendente dal gestionale ASD. Il PDF preliminare descrive componenti edge e cloud. Il perimetro v0.1.0 richiede esecuzione locale, una camera e un atleta.

## Decisione

Monorepo con FastAPI e Angular nativi, PostgreSQL separato tramite Compose e configurazione locale condivisa. Python 3.12 e Node 22 sono le linee iniziali. Angular 21 e TypeScript 5.9 seguono la [matrice di compatibilità Angular](https://angular.dev/reference/versions). Le versioni concrete sono nei lockfile e nella CI. PostgreSQL usa il ramo 16 con tag puntuale. Lo stato del processo API e quello del DB hanno controlli distinti.

Lo stack concordato per gli incrementi pertinenti comprende OpenCV e FFmpeg, PyTorch e ONNX, SQLAlchemy e Alembic, Pytest e Playwright, Parquet. Le dipendenze di inferenza saranno selezionate dopo verifica su Windows. L'abilitazione GPU richiede una prova di calcolo con il runtime scelto e un percorso CPU verificato.

## Conseguenze

Lo sviluppatore può compilare e testare API e web senza lanciare Docker. I servizi web si arrestano dal terminale che li esegue. PostgreSQL usa un proprio progetto, volume e rete. Le verifiche per database e runtime restano ripetibili in CI.

La revisione dello Step 01 rende esplicita la scelta del daemon Docker locale (named pipe Windows) e usa la porta DB risolta da Compose per il controllo dei conflitti. La readiness PostgreSQL è verificata su TCP. API e web condividono la risoluzione Python delle porte per mantenere coerenti controllo e avvio.
