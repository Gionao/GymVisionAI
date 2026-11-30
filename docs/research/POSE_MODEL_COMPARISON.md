# Confronto prestazionale · step09-synthetic-v1

Windows, Python 3.12.10, MediaPipe 0.10.21 su CPU, PyAV 15.1.0. I tre record hanno gli stessi checksum delle fixture, 3 warm-up e 15 campioni per fixture. I risultati rappresentano una singola esecuzione per modello su un corpus sintetico.

| Modello | Mediana illustrazione (ms) | p95 illustrazione (ms) | FPS apertura, decodifica e inferenza |
| --- | ---: | ---: | ---: |
| Pose Lite · body | 65,70 | 74,96 | 18,64 |
| Pose Full · body | 75,20 | 90,72 | 14,80 |
| Holistic Solutions · high_detail | 115,90 | 149,55 | 11,38 |

Tutti hanno decodificato 60 frame sui 60 generati. Sul frame vuoto i 12 landmark comuni erano assenti. Sulle altre tre fixture ciascun modello ha prodotto coordinate finite per i 12 punti comuni nell'ultimo campione. Holistic ha inoltre restituito 468 coordinate facciali e nessuna mano sulle tre illustrazioni. La disponibilità dei punti sulla figura occlusa o invertita non ne verifica la correttezza.

Pose Lite ha la latenza più bassa in queste condizioni e resta la baseline CPU dello sviluppo. La prova non basta a selezionare un modello deep per l’uso ginnico, né a garantire un frame rate di cattura. Accuratezza, energia, VRAM, drop della camera e qualità del tracking restano non misurati. [Record JSON della prova](../experiments/step09)
