"""Consent-scoped replay and export of immutable analysis artifacts."""
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from typing import Annotated, Literal
from uuid import UUID
from hashlib import file_digest
import json
import os
import subprocess

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy import select
from starlette.background import BackgroundTask

from .contracts import Input
from .database import ROOT
from .repository import Problem, get_row, job_access, permitted_video, run_artifacts, scoped
from .schema_v1 import LOCAL_ORG, analysis_jobs, analysis_runs
from .storage import storage_path

router = APIRouter(prefix="/api/v1")
slots = BoundedSemaphore(2)
ExportKind = Literal["mp4", "json", "csv", "parquet", "report", "text"]
FORMATS = {
    "mp4": ("mp4", "video/mp4"), "json": ("json", "application/json"),
    "csv": ("csv", "text/csv"), "parquet": ("parquet", "application/vnd.apache.parquet"),
    "report": ("json", "application/json"), "text": ("txt", "text/plain"),
    "zip": ("zip", "application/zip"),
}


class ExportRequest(Input):
    kinds: list[ExportKind]
    include_face: bool = False


def load_run(settings, job_id, run_id):
    with settings.engine.connect() as connection:
        job = job_access(connection, job_id)
        video = permitted_video(connection, job["video_id"])
        run = get_row(connection, select(analysis_runs).where(
            scoped(analysis_runs, run_id), analysis_runs.c.job_id == job_id,
            analysis_runs.c.state == "completed"))
        artifacts = {item["kind"]: item for item in run_artifacts(connection, run_id)} if run else {}
    if not {"overlay", "landmarks", "mapping"} <= artifacts.keys():
        raise Problem(404, "replay_unavailable", "Replay non disponibile per questa elaborazione")
    return video, run, artifacts


def run_operation(interpreter, operation, parquet, mapping, output, args=()):
    if not slots.acquire(timeout=5):
        raise Problem(503, "replay_busy", "Replay occupato. Riprova tra poco.")
    try:
        environment = os.environ.copy()
        environment.pop("GYMVISION_DB_PASSWORD", None)
        subprocess.run([str(interpreter), "-m", "pose_tracking.replay", operation, str(parquet),
                        str(mapping), str(output), *map(str, args)], cwd=ROOT, env=environment,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=300 if operation == "export" else 30, check=True)
    except (subprocess.SubprocessError, OSError) as error:
        raise Problem(503, "replay_processing_failed", "Impossibile preparare il risultato richiesto") from error
    finally:
        slots.release()


def artifact_path(settings, artifacts, kind):
    item = artifacts[kind]
    return storage_path(settings, item["storage_key"])


@lru_cache(maxsize=2)
def cached_index(interpreter, parquet, mapping, parquet_checksum, mapping_checksum):
    with TemporaryDirectory() as tmp:
        output = Path(tmp) / "index.json"
        run_operation(interpreter, "index", parquet, mapping, output)
        return json.loads(output.read_text(encoding="utf8"))


@lru_cache(maxsize=12)
def cached_page(interpreter, parquet, mapping, checksum, start, faces):
    with TemporaryDirectory() as tmp:
        output = Path(tmp) / "frames.json"
        arguments = ("--index", start, "--faces") if faces else ("--index", start)
        run_operation(interpreter, "page", parquet, mapping, output, arguments)
        return json.loads(output.read_text(encoding="utf8"))


def index_for(settings, artifacts):
    return cached_index(settings.pose_python, artifact_path(settings, artifacts, "landmarks"),
                        artifact_path(settings, artifacts, "mapping"),
                        artifacts["landmarks"]["sha256"], artifacts["mapping"]["sha256"])


@router.get("/videos/{video_id}/replays")
def list_replays(video_id: UUID, request: Request):
    settings = request.app.state.backend
    with settings.engine.connect() as connection:
        permitted_video(connection, video_id)
        query = select(analysis_runs.c.id, analysis_runs.c.job_id, analysis_runs.c.created_at,
                       analysis_runs.c.runtime).join(analysis_jobs, analysis_jobs.c.id == analysis_runs.c.job_id)
        query = query.where(analysis_runs.c.state == "completed", analysis_jobs.c.organization_id == LOCAL_ORG,
                            analysis_jobs.c.organization_id == analysis_runs.c.organization_id,
                            analysis_jobs.c.video_id == video_id).order_by(analysis_runs.c.created_at.desc()).limit(100)
        return [{"id": row.id, "job_id": row.job_id, "created_at": row.created_at,
                 "model": (row.runtime or {}).get("model_id"), "version": (row.runtime or {}).get("version")}
                for row in connection.execute(query)]


@router.get("/analyses/{job_id}/runs/{run_id}/replay")
def replay_index(job_id: UUID, run_id: UUID, request: Request):
    settings = request.app.state.backend
    video, _, artifacts = load_run(settings, job_id, run_id)
    data = index_for(settings, artifacts)
    metadata = video["media_metadata"]
    return data | {"video_id": video["id"], "annotated_artifact": artifacts["overlay"]["id"],
                   "clean_artifact": artifacts.get("clean", {}).get("id"),
                   "average_rate": metadata.get("average_rate")}


@router.get("/analyses/{job_id}/runs/{run_id}/replay/frames")
def replay_frames(job_id: UUID, run_id: UUID, request: Request, start: Annotated[int, Query(ge=0)] = 0,
                  include_face: bool = False):
    settings = request.app.state.backend
    _, _, artifacts = load_run(settings, job_id, run_id)
    return cached_page(settings.pose_python, artifact_path(settings, artifacts, "landmarks"),
                       artifact_path(settings, artifacts, "mapping"), artifacts["landmarks"]["sha256"], start, include_face)


@router.get("/analyses/{job_id}/runs/{run_id}/replay/frame/{frame_index}")
def replay_frame(job_id: UUID, run_id: UUID, frame_index: int, request: Request,
                 view: Literal["clean", "annotated", "original"] = "annotated"):
    settings = request.app.state.backend
    video, _, artifacts = load_run(settings, job_id, run_id)
    if frame_index < 0 or frame_index >= len(index_for(settings, artifacts)["timing"]):
        raise Problem(404, "invalid_frame", "Fotogramma non disponibile")
    if view == "clean" and "clean" not in artifacts:
        raise Problem(404, "clean_unavailable", "Proxy originale non disponibile")
    media = (storage_path(settings, video["storage_key"]) if view == "original"
             else artifact_path(settings, artifacts, "clean" if view == "clean" else "overlay"))
    arguments = ["--index", frame_index, "--media", media]
    if view == "original":
        arguments.extend(("--original", "--stream-index", video["media_metadata"]["stream_index"]))
    return render_file(settings, job_id, run_id, artifacts, "frame", "png", "image/png", arguments)


def render_file(settings, job_id, run_id, artifacts, operation, extension, content_type, arguments,
                provenance=None):
    staging = TemporaryDirectory(prefix="gymvision-replay-")
    try:
        folder = Path(staging.name)
        output = folder / f"gymvision-{run_id}.{extension}"
        if provenance is not None:
            metadata = folder / "metadata.json"
            metadata.write_text(json.dumps(provenance), encoding="utf8")
            arguments = [*arguments, "--provenance", metadata]
        run_operation(settings.pose_python, operation, artifact_path(settings, artifacts, "landmarks"),
                      artifact_path(settings, artifacts, "mapping"), output, arguments)
        load_run(settings, job_id, run_id)
        headers = {"X-Content-Type-Options": "nosniff"}
        if operation == "export":
            with output.open("rb") as handle:
                headers["X-Checksum-SHA256"] = file_digest(handle, "sha256").hexdigest()
        return FileResponse(output, media_type=content_type,
                            filename=output.name if operation == "export" else None,
                            headers=headers,
                            background=BackgroundTask(staging.cleanup))
    except BaseException:
        staging.cleanup()
        raise


def export_response(settings, job_id, run_id, format, kinds, faces):
    _, run, artifacts = load_run(settings, job_id, run_id)
    extension, content_type = FORMATS[format]
    if format == "mp4":
        return FileResponse(artifact_path(settings, artifacts, "overlay"), media_type=content_type,
                            filename=f"gymvision-{run_id}.mp4",
                            headers={"X-Content-Type-Options": "nosniff", "X-Checksum-SHA256": artifacts["overlay"]["sha256"]})
    provenance = {key: run[key] for key in ("configuration", "code_version", "duration_ms")}
    arguments = ["--media", artifact_path(settings, artifacts, "overlay"), "--kinds", *kinds]
    if faces:
        arguments.append("--faces")
    return render_file(settings, job_id, run_id, artifacts, "export", extension, content_type, arguments, provenance)


@router.get("/analyses/{job_id}/runs/{run_id}/export/{kind}")
def download_export(job_id: UUID, run_id: UUID, kind: ExportKind, request: Request, include_face: bool = False):
    return export_response(request.app.state.backend, job_id, run_id, kind, [kind], include_face)


@router.get("/analyses/{job_id}/runs/{run_id}/export")
def download_selected(job_id: UUID, run_id: UUID, request: Request,
                      kinds: Annotated[list[ExportKind], Query(min_length=1, max_length=6)],
                      include_face: bool = False):
    return export_response(request.app.state.backend, job_id, run_id, "zip",
                           list(dict.fromkeys(kinds)), include_face)


@router.post("/analyses/{job_id}/runs/{run_id}/export")
def download_bundle(job_id: UUID, run_id: UUID, body: ExportRequest, request: Request):
    kinds = list(dict.fromkeys(body.kinds))
    if not kinds or len(body.kinds) > len(FORMATS) - 1:
        raise Problem(422, "invalid_export_selection", "Seleziona da uno a sei artefatti")
    return export_response(request.app.state.backend, job_id, run_id, "zip", kinds, body.include_face)
