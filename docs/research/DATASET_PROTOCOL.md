# Protocollo dataset

## Origine e accesso

Il catalogo registra filmati già importati con consenso attivo per l'analisi. Usare materiale sintetico o riprese di adulti autorizzati. La voce origine è un'attestazione dell'operatore. Conservare le prove di autorizzazione in un registro separato, senza nomi, credenziali o copie dei video nel repository.

Da **Dataset**, scegli i filmati dall'archivio e registra disciplina, attrezzo, elemento, livello, vista, camera, luce, qualità e occlusione. Il server aggiunge risoluzione, FPS medi, rotazione, SHA-256, riferimento del consenso analisi e pseudonimo derivato dall'identità interna dell'atleta. Il training richiede un riferimento UUID esplicito per la finalità. Un UUID registra il riferimento all'autorizzazione dichiarata e il titolare conserva e verifica la prova. Questo step non addestra modelli.

Ogni versione contiene fino a 200 filmati. Il server ordina i record per checksum e identifica il manifest con SHA-256 del JSON UTF-8 compatto a chiavi ordinate. I duplicati di contenuto nella stessa versione sono respinti. Ripetere un manifest attivo restituisce la stessa versione. Una modifica crea una versione successiva del dataset.

## Corpus e split futuri

Il corpus eseguito contiene frame sintetici, senza filmati autorizzati di adulti disponibili. Per una futura raccolta includere, quando disponibili, verticali, ruote, capovolte, rondate, flick, acrobatica, parallele, sbarra, fungo e cavallo, anelli, trave, asimmetriche, volteggio e trampolino. Annotare le combinazioni effettivamente presenti e le condizioni di ripresa, senza interpolare categorie mancanti.

Usare pseudonimi separati per sessione e palestra. Raggruppare per componenti connesse dei legami atleta, sessione, palestra e checksum prima di assegnare split. Se un gruppo attraversa più sedi o sessioni, assegnarlo interamente a uno split. Escludere dai confronti tra split gli elementi privi delle chiavi di gruppo richieste. Conservare seed e manifest di assegnazione, verificare duplicati esatti e revisionare derivati o quasi duplicati. Nessuno split di addestramento è stato prodotto.

## Revoca e cancellazione

La revoca del consenso analisi o il ritiro di un filmato revocano tutte le versioni che lo contengono. La revoca di un riferimento training revoca le versioni coinvolte e impedisce di riutilizzare il riferimento. Le nuove versioni possono includere lo stesso filmato per analisi se il consenso analisi è ancora attivo. Il consenso concesso di nuovo non riattiva versioni revocate.

La revoca blocca i download e i collegamenti di annotazione della versione. L'operatore controlla e rimuove le copie esportate, i task e i backup soggetti a cancellazione secondo il perimetro dell'autorizzazione. Al termine registra l'avvenuta verifica nella UI. Il server conserva la traccia della versione e dell'avvenuta conferma. La conferma non cancella automaticamente file fisici nel repository media, backup o copie esterne. La cancellazione fisica richiede una procedura autorizzata a parte dopo aver verificato gli altri usi legittimi delle risorse.
