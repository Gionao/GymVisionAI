"""Execute and verify small, deterministic CPU and CUDA workloads."""
import argparse
import json
import platform
import subprocess
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter

from .pose import select_verified_device


def timed(operation, sync=lambda: None):
    operation()
    sync()
    samples = []
    for _ in range(20):
        start = perf_counter()
        value = operation()
        sync()
        samples.append((perf_counter() - start) * 1000)
    return value, round(median(samples), 3)


def torch_probe(device, allow_fallback):
    import torch

    def run(target):
        x = torch.ones((512, 512), device=target)
        sync = torch.cuda.synchronize if target == "cuda" else lambda: None
        if target == "cuda":
            torch.cuda.reset_peak_memory_stats()
        value, elapsed = timed(lambda: x @ x, sync)
        if value.device.type != target or not torch.all(value == 512).item():
            raise RuntimeError("Unexpected PyTorch matmul result")
        metrics = {"p50_ms": elapsed}
        if target == "cuda":
            metrics["peak_allocated_vram_bytes"] = torch.cuda.max_memory_allocated()
        return metrics

    failure = None
    metrics = None
    if device == "gpu":
        try:
            if not torch.cuda.is_available():
                raise RuntimeError("torch.cuda.is_available() is false")
            metrics = run("cuda")
        except (RuntimeError, OSError) as error:
            failure = str(error)
    effective, reason = select_verified_device(device, allow_fallback, failure)
    return {"version": torch.__version__, "cuda_build": torch.version.cuda,
            "cuda_available": torch.cuda.is_available(), "requested": device,
            "effective": effective, "fallback_reason": reason,
            **(metrics if effective == "gpu" else run("cpu"))}


def onnx_probe(device, allow_fallback):
    import numpy as np
    import onnx
    import onnxruntime as ort
    from onnx import TensorProto, helper

    shape = [512, 512]
    tensor = TensorProto.FLOAT
    graph = helper.make_graph(
        [helper.make_node("MatMul", ["X", "X"], ["Y"])], "probe",
        [helper.make_tensor_value_info("X", tensor, shape)],
        [helper.make_tensor_value_info("Y", tensor, shape)])
    model = helper.make_model(graph, ir_version=10, opset_imports=[helper.make_opsetid("", 18)])
    onnx.checker.check_model(model)
    data = {"X": np.ones(shape, dtype=np.float32)}

    def run(provider):
        with tempfile.TemporaryDirectory() as directory:
            options = ort.SessionOptions()
            options.enable_profiling = True
            options.profile_file_prefix = str(Path(directory) / "ort")
            session = ort.InferenceSession(model.SerializeToString(), options, providers=[provider])
            try:
                session.disable_fallback()
                if provider not in session.get_providers():
                    raise RuntimeError(f"{provider} did not initialize: {session.get_providers()}")
                value = session.run(None, data)[0]
            finally:
                profile = session.end_profiling()
                del session
            events = json.loads(Path(profile).read_text(encoding="utf-8"))
        actual = {event.get("args", {}).get("provider") for event in events
                  if event.get("args", {}).get("op_name") == "MatMul"}
        if actual != {provider} or not np.all(value == 512):
            raise RuntimeError(f"Unexpected ONNX result or MatMul provider: {actual}")
        # Measure with profiling disabled after independently verifying node placement.
        session = ort.InferenceSession(model.SerializeToString(), providers=[provider])
        session.disable_fallback()
        if provider not in session.get_providers():
            raise RuntimeError(f"{provider} did not initialize for timing")
        _, elapsed = timed(lambda: session.run(None, data))
        return {"provider": provider, "p50_ms": elapsed}

    requested = "CUDAExecutionProvider" if device == "gpu" else "CPUExecutionProvider"
    failure = None
    metrics = None
    if device == "gpu":
        try:
            # On Windows the CUDA PyTorch wheel can supply the matching runtime DLLs.
            ort.preload_dlls()
            metrics = run(requested)
        except Exception as error:
            failure = f"{type(error).__name__}: {error}"
    effective, reason = select_verified_device(device, allow_fallback, failure)
    return {"version": ort.__version__, "available_providers": ort.get_available_providers(),
            "requested_provider": requested, "effective": effective, "fallback_reason": reason,
            **(metrics if effective == "gpu" else run("CPUExecutionProvider"))}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", choices=("cpu", "gpu"), default="cpu")
    parser.add_argument("--allow-cpu-fallback", action="store_true")
    args = parser.parse_args()
    output = {"python": platform.python_version(), "platform": platform.platform()}
    try:
        hardware = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,driver_version,memory.total,memory.used",
             "--format=csv"], capture_output=True, text=True, check=True, timeout=10)
        output["nvidia_smi_snapshot"] = hardware.stdout.strip()
    except (OSError, subprocess.SubprocessError) as error:
        output["nvidia_smi_error"] = str(error)
    failed = False
    for probe in (torch_probe, onnx_probe):
        try:
            output[probe.__name__] = probe(args.device, args.allow_cpu_fallback)
        except Exception as error:
            failed = True
            output[probe.__name__] = {"requested": args.device,
                                      "error": f"{type(error).__name__}: {error}"}
    print(json.dumps(output, indent=2))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
