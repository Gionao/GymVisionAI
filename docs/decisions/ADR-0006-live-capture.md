# ADR-0006 · Cattura live Windows e WebRTC locale

Stato accettato alla chiusura dello Step 06, il 30 novembre 2026.

Il coordinatore gestisce una sorgente attiva per processo. Anteprima, posa e registrazione consumano in parallelo con limiti distinti. L'inferenza campiona in base al tempo di servizio e usa la pipeline Pose Lite CPU. La registrazione conserva la relazione fra tempo monotono e PTS dei frame in un file separato. La console rimane su loopback.

Il pairing mobile usa WebRTC con segnalazione HTTPS dedicata sulla LAN, token breve monouso e microfono disattivato. La scelta copre Safari su iPhone 13 e i browser Samsung Internet e Chrome su Android come obiettivi di compatibilità. Le verifiche su dispositivi sono riportate per browser. L'inventario conserva il tipo storico iPhone e aggiunge smartphone. Per le sorgenti IP l'operatore abilita endpoint precisi. La prima implementazione supporta HTTP MPEG-TS e RTMP locale sperimentale. RTSP resta aperto per il controllo delle destinazioni dopo redirect. [Contratti ed esiti](../architecture/LIVE_CAPTURE.md)

La revisione conferma la decisione di mantenere RTSP fuori dalla build fino alla verifica dell'isolamento delle destinazioni, compresi i redirect. L'esito della richiesta DESCRIBE della D-Link attesta l'accesso ai metadati del flusso H.264.
