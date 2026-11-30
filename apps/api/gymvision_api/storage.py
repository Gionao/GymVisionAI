"""Local media storage with generated names and checked containment."""
from hashlib import file_digest
import json
from pathlib import Path
import subprocess
import sys

from .database import ROOT

ARTIFACTS = {
    "landmarks": ("landmarks.parquet", "application/vnd.apache.parquet"),
    "clean": ("clean.mp4", "video/mp4"),
    "overlay": ("overlay.mp4", "video/mp4"),
    "mapping": ("mapping.json", "application/json"),
}


class StorageError(ValueError):
    pass


def storage_path(settings, key: str) -> Path:
    parts = key.split("/")
    if any(not part or part in {".", ".."} or "\\" in part or ":" in part for part in parts):
        raise StorageError("Invalid storage key")
    target = settings.storage.joinpath(*parts).resolve()
    if target == settings.storage or not target.is_relative_to(settings.storage):
        raise StorageError("Storage key escapes managed directory")
    return target


def probe_video(settings, path):
    try:
        result = subprocess.run(
            [sys.executable, "-m", "video_processing", "--ffprobe", settings.ffprobe, "probe", str(path)],
            cwd=ROOT, capture_output=True, timeout=90, check=False)
    except (subprocess.TimeoutExpired, OSError) as error:
        raise StorageError("Video probe could not run") from error
    if result.returncode:
        raise StorageError("Video is invalid or its container or codec is unsupported")
    return json.loads(result.stdout)


def describe_artifact(settings, key, kind):
    artifact = storage_path(settings, key)
    with artifact.open("rb") as handle:
        digest = file_digest(handle, "sha256").hexdigest()
    return {"storage_key": key, "kind": kind, "sha256": digest, "size_bytes": artifact.stat().st_size}
