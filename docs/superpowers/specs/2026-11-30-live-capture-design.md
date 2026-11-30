# Step 06 · Cattura live

## Obiettivo

Acquisire una sola sorgente per volta, per un solo atleta adulto autorizzato o una fixture sintetica. Mostrare un'anteprima e l'esito progressivo della posa, registrare il video senza sovraimpressioni e collegare coordinate e metriche ai fotogrammi. La dashboard completa e gli export della release appartengono agli step successivi.

## Scelta del trasporto mobile

WebRTC è stato confermato per iPhone 13 con Safari e Samsung Galaxy con Android, usando Samsung Internet e Chrome. L'alternativa valutata consisteva nell'invio di singoli fotogrammi tramite WebSocket su TLS. Avrebbe semplificato il ricevitore, con un costo di codifica a ogni fotogramma e un controllo della frequenza a carico del client. WebRTC usa il supporto video dei browser e consente di osservare anche le statistiche di trasporto.

## Sorgenti e ciclo di vita

Un coordinatore possiede la singola sorgente attiva e serializza apertura, sostituzione e arresto. Il contratto VideoSource espone open, read, start, stop, status, capabilities e close. OpenCV acquisisce da dispositivi Windows, incluse webcam integrate, USB, camere virtuali e schede supportate dal driver. L'enumerazione e la verifica dei profili hanno limiti espliciti. La UI distingue la modalità richiesta, quella negoziata e gli FPS osservati. FFmpeg acquisisce RTSP, HTTP e RTMP sperimentale. Fixture sintetiche e file locali riprodotti al ritmo dei PTS esercitano lo stesso ciclo di vita.

Il coordinatore assegna un Source ID per attivazione e usa il Camera ID dell'inventario quando disponibile. Ogni fotogramma ha numero progressivo e timestamp monotono del PC. La registrazione associa il numero del fotogramma al PTS emesso e conserva la relazione con l'origine monotona. Un cambio di dimensioni durante la registrazione chiude il segmento con stato esplicito. Timeout, disconnessione e riconnessione hanno transizioni osservabili. Arresto e cambio sorgente liberano dispositivo, processi e sessione di trasporto.

## Registrazione, anteprima e posa

La pipeline usa tre consumatori con limiti distinti. L'anteprima mantiene l'ultimo fotogramma. La registrazione usa una coda limitata e pubblica i file dopo la finalizzazione. Se il writer non tiene il passo, il sistema segnala l'overflow, contabilizza i fotogrammi scartati e conclude la registrazione con uno stato esplicito. L'inferenza su CPU usa l'ambiente isolato dello Step 04, con un solo fotogramma in elaborazione. Riduce la frequenza di campionamento quando cresce il tempo di servizio. Riusare il tracker, la ROI manuale e l'overlay esistenti. Associare ogni risultato al fotogramma sorgente ed evitare sovraimpressioni fuori sincronia.

Il sistema verifica il consenso all'attivazione e all'avvio della registrazione. La revoca durante la cattura arresta registrazione e inferenza. L'operatore avvia e arresta registrazione e inferenza separatamente. La UI locale espone stato, modalità effettiva, anteprima, selezione del soggetto e collegamento agli artefatti. La persistenza riusa Camera ID, atleta, consensi e sessioni dello Step 05. Video, coordinate e mapping restano sotto la radice di storage gestita. I contatori distinguono perdite note della sorgente, scarti di registrazione, sostituzioni dell'anteprima e campioni saltati dall'inferenza. La latenza misurata sul PC decorre dalla ricezione del fotogramma. Le statistiche WebRTC consentono di osservare separatamente le perdite di trasporto disponibili.

## Pairing e rete

L'API di controllo resta su loopback. Un servizio mobile dedicato espone soltanto pagina di pairing e segnalazione autenticata, su un indirizzo LAN configurato e HTTPS con certificato attendibile dai telefoni. L'operatore emette un QR e un URL con segreto nel frammento, da scambiare una volta entro una scadenza breve. Il ricevitore usa lo stesso controllo dello slot del coordinatore e accetta una sola sessione attiva e una sola traccia video. La pagina richiede la camera in seguito a un'azione dell'utente e imposta audio disattivato. I peer usano la LAN senza STUN o TURN esterni. La segnalazione verifica l'origine e i candidati ICE sono vincolati alla LAN autorizzata, comprese le eventuali risoluzioni mDNS. Revoca, timeout e disconnessione chiudono la sessione e il ricevitore. Una riconnessione mobile richiede un nuovo pairing.

Le sorgenti IP si selezionano da configurazione locale, con destinazioni, protocolli e porte autorizzati esplicitamente. Il client di controllo passa un identificatore di sorgente. La connessione è vincolata alla destinazione approvata anche dopo la risoluzione. Redirect, listen, protocolli secondari e connessioni verso endpoint diversi devono essere disabilitati o bloccati dal trasporto. L'adapter rifiuta le modalità per cui questi vincoli non sono realizzabili. URL con credenziali, token e dettagli FFmpeg potenzialmente sensibili sono esclusi da risposte e log. La configurazione privata resta locale.

## Verifica e accettazione

Su Windows, testare fixture sintetiche, file riprodotti come stream, concorrenza tra avvii, timestamp e PTS, release, timeout, disconnessione e sovraccarico. Verificare la separazione registrazione/posa, il rifiuto di destinazioni IP non autorizzate e il pairing con scadenza, riuso e revoca. Una prova con runtime pose reale deve produrre risultati attribuibili al modello, anche quando il modello non rileva un soggetto.

Per iPhone 13 e per almeno un Samsung Galaxy, registrare modello, sistema, versione del browser, modalità acquisita e FPS misurati. Provare QR, permessi camera, disconnessione, revoca, assenza audio, registrazione e inferenza. Riportare singolarmente Safari, Samsung Internet e Chrome nella matrice come verificato, sperimentale o non testato, con la stessa evidenza per le altre sorgenti. Conservare i risultati effettivi e la checklist hardware nella documentazione italiana dello step.

Il PDF tecnico consultato consta di 23 pagine. Il digest coincide con il riferimento registrato in docs/reference/README.md.
