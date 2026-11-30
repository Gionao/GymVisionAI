# Compatibilità hardware osservata

| Componente | Evidenza | Stato |
| --- | --- | --- |
| Windows nativo e PostgreSQL in Docker | Suite isolata di release | Verificato sul PC di sviluppo |
| NVIDIA RTX 4060 Laptop, driver 621.40, 8188 MiB | Enumerazione mediante doctor. Probe CUDA PyTorch e ONNX Runtime allo Step 02 | Posa GPU non verificata |
| ACER HD User Facing, DirectShow 0 | Step 06, 640 × 480 e 29,7 FPS, registrazione, posa e riapertura | Storico, prova fisica da ripetere sul candidato |
| iPhone 13, Safari | Step 06, 360 × 640 e 25,0 FPS osservati, registrazione, posa e revoca dalla console | Storico, UI Angular su telefono da verificare |
| Samsung Galaxy, Chrome | Step 06, pairing e posa riusciti. Registrazione interrotta dopo cambio risoluzione | Parziale |
| Samsung Internet, camera USB, virtuale o scheda di acquisizione | Evidenza insufficiente | Non certificati |
| IP HTTP MPEG-TS | Decoder su endpoint sintetico e gestione dei limiti verificati dalla suite | Camera IP fisica non provata |
| RTMP | Publisher sintetico FFmpeg su loopback | Sperimentale |
| RTSP | Adapter assente | Fuori dal candidato |

I valori storici appartengono alle sessioni documentate. [Evidenze Step 06](architecture/LIVE_CAPTURE.md) · [Runtime Step 02](research/POSE_MODEL_EVALUATION.md)
