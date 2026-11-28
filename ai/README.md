# Nucleo AI

Il nucleo espone `PoseEstimator`, gli adapter MediaPipe e la diagnostica indipendente di PyTorch e ONNX Runtime. Eseguire dalla radice del repository in PowerShell, con Python 3.12 a 64 bit.

```powershell
py -3.12 -m venv .runtime/pose
$posePython = '.runtime/pose/Scripts/python.exe'
& $posePython -m pip install -r ai/requirements-pose.txt
& $posePython -m ai.download_pose_models
& $posePython -m unittest ai.test_pose -v
& $posePython -m ai.benchmark_pose mediapipe-pose-lite .runtime/pose-models/pose_landmarker_lite.task --device gpu --allow-cpu-fallback
& $posePython -m ai.benchmark_pose mediapipe-pose-full .runtime/pose-models/pose_landmarker_full.task
& $posePython -m ai.benchmark_pose mediapipe-holistic-legacy --profile high_detail
& $posePython -m ai.benchmark_pose mediapipe-holistic-legacy --profile wholebody --iterations 3
```

Il downloader verifica SHA-256 prima di salvare i bundle Tasks. Holistic verifica gli asset già inclusi nella wheel Windows. I benchmark usano un frame uniforme e un'illustrazione generata in memoria. La stessa suite di smoke CPU è configurata nella CI Windows.

Per la diagnostica dei runtime usare un ambiente separato. La wheel CUDA di PyTorch 2.7.1 per Windows occupa circa 3,3 GB in download. ONNX Runtime GPU include anche il provider CPU.

```powershell
py -3.12 -m venv .runtime/pose-runtime
$runtimePython = '.runtime/pose-runtime/Scripts/python.exe'
& $runtimePython -m pip install -r ai/requirements-runtime.txt
& $runtimePython -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cu128
& $runtimePython -m ai.runtime_probe --device cpu
& $runtimePython -m ai.runtime_probe --device gpu --allow-cpu-fallback
```

Per un ambiente solo CPU, usare l'indice PyTorch `https://download.pytorch.org/whl/cpu`. Per richiedere CUDA in modo rigoroso, omettere `--allow-cpu-fallback`. Una prova fallita restituisce un codice di uscita diverso da zero e riporta l'errore.

[Risultati e confronto dei modelli](../docs/research/POSE_MODEL_EVALUATION.md) · [Decisione tecnica](../docs/decisions/ADR-0002-pose-runtime.md)
