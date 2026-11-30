# Linee guida di annotazione

Scegliere un frame tramite indice PTS. Annotare in coordinate continue dell'immagine dopo l'orientamento, con origine in alto a sinistra e indicazione della risoluzione. Registrare identificativo della versione dataset, checksum del filmato, time base, PTS, topologia, visibilità e versione del protocollo. Distinguere visibile, occluso, fuori quadro e indeterminato. Evitare di assegnare coordinate visibili a landmark non identificabili.

I confronti usano lo stesso sottoinsieme di spalle, gomiti, polsi, anche, ginocchia e caviglie. Includere condizioni documentate di inversione e occlusione. Piedi, dita e viso sono riportati a parte. Annotare la scala corporea in pixel secondo una definizione fissata prima del confronto. Valutare un sottoinsieme con doppia annotazione indipendente e risolvere i disaccordi prima di calcolare accuratezza. Il protocollo non attribuisce giudizi ginnici.

## Interscambio

- **CVAT** usa il file di URL, uno per riga, nel campo Remote source. Si tratta di una lista per creare task. I manifest nativi CVAT a livello frame seguono un formato diverso. [Sorgenti dei task CVAT](https://docs.cvat.ai/docs/workspace/tasks-page/)
- **Label Studio** importa l'elenco JSON con `data.video`. Configurare il tag video con `value="$video"`. [Importazione task Label Studio](https://labelstud.io/guide/tasks.html)
- I link sono di loopback, riferiti alla versione e soggetti a revoca. Il tool deve poter raggiungere GymVision dal medesimo contesto locale. Una VM o un container separato classifica il proprio loopback come locale a sé. In tal caso usare una copia controllata tramite il workflow di cancellazione. Una pagina web di origine diversa resta soggetta ai controlli di accesso e CORS. La compatibilità di import con installazioni CVAT o Label Studio non è stata provata in questo step.
