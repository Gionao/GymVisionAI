# ADR-0003 · Decodifica video incrementale e proxy

Stato: adottato per lo Step 03.

FFprobe ispeziona i metadati dichiarati da MP4/MOV. PyAV fornisce PTS razionali e pixel dallo stesso frame decodificato. OpenCV resta disponibile per altre elaborazioni, mentre in questo passaggio il lettore richiede la coppia PTS/time base del decoder. La pipeline usa CPU su Windows e lavora indipendentemente dal modulo pose.

Il proxy usa H.264 e riporta a zero il tempo del primo frame. Gli intervalli derivano dai PTS e la trasformazione spaziale dal formato orientato verso il proxy. La scrittura temporanea e il collegamento sul filesystem locale evitano di pubblicare un proxy parziale o sovrascrivere un risultato concorrente.

L'import segnala i casi in cui la timeline di acquisizione o montaggio slow motion resta ambigua. Le verifiche sono ripetibili su fixture sintetiche. [Pipeline video](../architecture/VIDEO_PIPELINE.md)
