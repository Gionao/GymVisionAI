# ADR-0008 · Replay su indice PTS e portabilità degli artefatti

Il frame-step richiede una corrispondenza deterministica con i PTS anche nei filmati a frequenza variabile. Il replay usa il Parquet prodotto dal worker come indice e legge i landmark a pagine. Il worker genera proxy pulito e annotato con la stessa mappa temporale, in spazio orientato. Per il frame-step il servizio decodifica e verifica il PTS richiesto. Per il playback usa i timestamp presentati dal browser quando disponibili.

Il client conserva un numero limitato di pagine e anticipa la lettura della pagina successiva a quella visualizzata.

Manteniamo gli artefatti originali del worker e generiamo export portabili in un processo locale limitato, riusando l'ambiente della posa. I download delle coordinate escludono i landmark facciali per impostazione predefinita. Lo ZIP include una distinta di file e checksum verificabili. Gli spazi di coordinate e la semantica dei punteggi sono dichiarati nel manifest.

La revisione DB aggiunge un tipo di artefatto derivato, senza alterare i run esistenti. Il downgrade rimuove i riferimenti DB a quel tipo di proxy. I file derivati già scritti rimangono nello storage locale. I marker rappresentano qualità, tracking e annotazioni dell'operatore.
