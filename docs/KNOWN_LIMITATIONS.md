# Limiti noti della v0.1.0-rc.1

- CPU verificata per la posa. La semplice enumerazione della GPU e i probe CUDA dello Step 02 sono evidenze separate. Accelerazione GPU della posa, VRAM, energia e latenza camera-to-PC restano non misurate.
- RTSP assente. Per IP è disponibile HTTP MPEG-TS configurato, con fixture software. RTMP è sperimentale e su loopback. Il cambio di risoluzione ha interrotto una registrazione Android storica.
- Requisito di una sorgente per processo e un atleta alla volta. Ripresa USB esterna, camera virtuale e acquisizione non certificate.
- I proxy del player sono video senza audio. Il confronto richiede il proxy pulito. Il replay nei browser diversi da Edge e su clip lunghe resta da caratterizzare. La riproduzione dell'originale dipende dai codec disponibili.
- Accuratezza non misurata in assenza di ground truth. Pose Lite è la baseline CPU sintetica. La copertura di mani, piedi e viso dipende da modello e input. Nessuna garanzia di rilevamento positivo delle mani nello studio.
- La revoca invalida i link e interrompe i flussi attraverso i controlli attivi. Le copie già esportate, i backup e i task esterni seguono il workflow manuale di verifica e cancellazione.
- Advisory Protobuf nel runtime MediaPipe e revisione delle licenze ancora aperti. Pubblicazione sospesa fino a decisione e nuova verifica. [Checklist](RELEASE_CHECKLIST.md)
