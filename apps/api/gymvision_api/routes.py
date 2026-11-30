"""Versioned local management and analysis endpoints."""
import asyncio
import os
from pathlib import Path
import re
import tempfile
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy import and_, func, insert, select, text, update
from sqlalchemy.exc import SQLAlchemyError

from .contracts import (AnalysisInput, AthleteInput, AthleteView, CameraInput, CameraView,
                        CaptureView, ConsentInput, ConsentView, JobView, ResultView, RunView, VideoView)
from .dataset import revoke_for_athlete, revoke_for_video
from .database import DatabaseConfigurationError
from .replay import export_response
from .repository import (Problem, audit, enqueue, get_row, job_access, job_runs, lock_organization,
                         permitted_video, registry_entries, request_cancel, require_consent,
                         require_row, run_artifacts, scoped)
from .schema_v1 import (LOCAL_ORG, analysis_jobs, analysis_runs, athletes, cameras, capture_sessions, consents,
                        media_assets, pose_artifacts, videos)
from .storage import ARTIFACTS, StorageError, probe_video, storage_path

router = APIRouter(prefix="/api/v1")
socket_router = APIRouter()
PageSize = Annotated[int, Query(ge=1, le=100)]
LOOPBACK_HOST = re.compile(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?", re.IGNORECASE)


def settings_of(request):
    return request.app.state.backend


def peer_allowed(connection, settings):
    hosts = connection.headers.getlist("host")
    return (len(hosts) == 1 and LOOPBACK_HOST.fullmatch(hosts[0]) is not None
            and connection.client is not None and connection.client.host in {"127.0.0.1", "::1"}
            and (connection.headers.get("origin") is None
                 or connection.headers["origin"] in settings.origins)
            and connection.headers.get("sec-fetch-site") != "cross-site")


@router.get("/health")
def health(request: Request):
    with settings_of(request).engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
    if revision != "0004_dataset_versions":
        raise Problem(503, "migration_required", "Database GymVision da migrare")
    return {"status": "ok", "database": "ready", "revision": revision}


@router.get("/diagnostics")
def diagnostics(request: Request):
    settings = settings_of(request)
    try:
        with settings.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        database = "reachable"
    except (SQLAlchemyError, DatabaseConfigurationError):
        database = "unavailable"
    return {"access": "loopback", "database": database, "max_upload_bytes": settings.max_upload_bytes,
            "pose_interpreter_present": settings.pose_python.is_file(), "verified_pose_device": "cpu",
            "worker_concurrency": 1}


@router.get("/models")
def available_models():
    return registry_entries()


def list_org(connection, table, limit):
    return [dict(row) for row in connection.execute(select(table).where(
        table.c.organization_id == LOCAL_ORG).order_by(table.c.created_at.desc(), table.c.id).limit(limit)
    ).mappings()]


@router.post("/athletes", status_code=201, response_model=AthleteView)
def create_athlete(body: AthleteInput, request: Request):
    with settings_of(request).engine.begin() as connection:
        row = get_row(connection, insert(athletes).values(
            organization_id=LOCAL_ORG, **body.model_dump(exclude={"adult_test"})).returning(athletes))
        audit(connection, "athlete.created", row["id"])
        return row


@router.get("/athletes", response_model=list[AthleteView])
def list_athletes(request: Request, limit: PageSize = 50):
    with settings_of(request).engine.connect() as connection:
        return list_org(connection, athletes, limit)


@router.post("/athletes/{athlete_id}/consents", status_code=201, response_model=ConsentView)
def add_consent(athlete_id: UUID, body: ConsentInput, request: Request):
    with settings_of(request).engine.begin() as connection:
        lock_organization(connection)
        require_row(connection, athletes, athlete_id)
        row = get_row(connection, insert(consents).values(
            organization_id=LOCAL_ORG, athlete_id=athlete_id, granted=body.granted,
            created_at=func.clock_timestamp()).returning(consents))
        if not body.granted:
            subject_videos = select(videos.c.id).where(
                videos.c.organization_id == LOCAL_ORG, videos.c.athlete_id == athlete_id)
            cancel_video_jobs(connection, analysis_jobs.c.video_id.in_(subject_videos))
            revoke_for_athlete(connection, athlete_id)
        audit(connection, "consent.granted" if body.granted else "consent.revoked", athlete_id)
        return row


@router.get("/athletes/{athlete_id}/consents", response_model=list[ConsentView])
def list_consents(athlete_id: UUID, request: Request, limit: PageSize = 50):
    with settings_of(request).engine.connect() as connection:
        require_row(connection, athletes, athlete_id)
        return [dict(row) for row in connection.execute(select(consents).where(
            consents.c.organization_id == LOCAL_ORG, consents.c.athlete_id == athlete_id
        ).order_by(consents.c.created_at.desc()).limit(limit)).mappings()]


@router.get("/cameras", response_model=list[CameraView])
def list_cameras(request: Request, limit: PageSize = 50):
    with settings_of(request).engine.connect() as connection:
        return list_org(connection, cameras, limit)


@router.post("/cameras", status_code=201, response_model=CameraView)
def create_camera(body: CameraInput, request: Request):
    with settings_of(request).engine.begin() as connection:
        row = get_row(connection, insert(cameras).values(
            organization_id=LOCAL_ORG, **body.model_dump()).returning(cameras))
        audit(connection, "camera.created", row["id"])
        return row


@router.put("/cameras/{camera_id}", response_model=CameraView)
def configure_camera(camera_id: UUID, body: CameraInput, request: Request):
    with settings_of(request).engine.begin() as connection:
        require_row(connection, cameras, camera_id)
        row = get_row(connection, update(cameras).where(scoped(cameras, camera_id))
                      .values(**body.model_dump()).returning(cameras))
        audit(connection, "camera.updated", camera_id)
        return row


def authorize_upload(settings, athlete_id):
    with settings.engine.connect() as connection:
        require_row(connection, athletes, athlete_id)
        require_consent(connection, athlete_id)


def store_video(settings, athlete_id, temporary, suffix, *, capture_session_id=None):
    try:
        metadata = probe_video(settings, temporary)
    except StorageError as error:
        raise Problem(422, "invalid_video", str(error)) from error
    content_type = "video/mp4" if suffix == ".mp4" else "video/quicktime"
    final = None
    committed = False
    try:
        with settings.engine.begin() as connection:
            lock_organization(connection)
            require_consent(connection, athlete_id)
            existing = get_row(connection, select(videos.c.id, videos.c.withdrawn_at).where(
                videos.c.organization_id == LOCAL_ORG, videos.c.athlete_id == athlete_id,
                videos.c.sha256 == metadata["sha256"]))
            if existing:
                if existing["withdrawn_at"] is not None:
                    raise Problem(409, "video_withdrawn", "Il video è stato ritirato")
                return permitted_video(connection, existing["id"]), False
            video_id = uuid4()
            key = f"videos/{video_id}{suffix}"
            target = storage_path(settings, key)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.link(temporary, target)
            final = target
            connection.execute(insert(videos).values(
                id=video_id, organization_id=LOCAL_ORG, athlete_id=athlete_id,
                sha256=metadata["sha256"], media_metadata=metadata, capture_session_id=capture_session_id))
            connection.execute(insert(media_assets).values(
                organization_id=LOCAL_ORG, video_id=video_id, storage_key=key,
                content_type=content_type, size_bytes=metadata["size_bytes"]))
            audit(connection, "video.uploaded", video_id)
            video = permitted_video(connection, video_id)
        committed = True
        return video, True
    except Exception:
        if final is not None and not committed:
            # A lost connection can leave commit uncertain. Remove only after confirming absence.
            try:
                with settings.engine.connect() as connection:
                    present = connection.execute(select(media_assets.c.id).where(
                        media_assets.c.storage_key == key)).scalar_one_or_none()
                if present is None:
                    final.unlink(missing_ok=True)
            except (SQLAlchemyError, OSError):
                pass
        raise


@router.post("/videos", status_code=201, response_model=VideoView, responses={200: {"model": VideoView}},
             openapi_extra={"requestBody": {"required": True, "content": {
                 "application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}})
async def upload_video(request: Request, response: Response, athlete_id: UUID,
                       filename: Annotated[str, Query(min_length=1, max_length=150)]):
    settings = settings_of(request)
    suffix = Path(filename).suffix.lower()
    if suffix not in {".mp4", ".mov"} or any(character in filename for character in ("/", "\\", ":")):
        raise Problem(422, "invalid_filename", "Specificare un nome MP4 o MOV senza percorso")
    if request.headers.get("content-type", "").split(";")[0] not in {
            "application/octet-stream", "video/mp4", "video/quicktime"}:
        raise Problem(415, "unsupported_content_type", "Inviare il video come corpo binario")
    length = request.headers.get("content-length")
    if length is not None and (not length.isdecimal() or len(length) > 20):
        raise Problem(400, "invalid_length", "Content-Length non valido")
    if length is not None and int(length) > settings.max_upload_bytes:
        raise Problem(413, "upload_too_large", "Video oltre il limite configurato")
    await run_in_threadpool(authorize_upload, settings, athlete_id)
    staging = storage_path(settings, ".upload")
    staging.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=staging) as temporary:
        path = Path(temporary) / ("upload" + suffix)
        total = 0
        with path.open("xb") as handle:
            async for chunk in request.stream():
                total += len(chunk)
                if total > settings.max_upload_bytes:
                    raise Problem(413, "upload_too_large", "Video oltre il limite configurato")
                if chunk:
                    await run_in_threadpool(handle.write, chunk)
        if total == 0:
            raise Problem(422, "empty_video", "Video vuoto")
        video, created = await run_in_threadpool(store_video, settings, athlete_id, path, suffix)
    response.status_code = 201 if created else 200
    return video


@router.get("/capture-sessions", response_model=list[CaptureView])
def list_capture_sessions(request: Request, limit: PageSize = 50):
    latest = select(consents.c.granted).where(
        consents.c.organization_id == capture_sessions.c.organization_id,
        consents.c.athlete_id == capture_sessions.c.athlete_id,
    ).order_by(consents.c.created_at.desc(), consents.c.id.desc()).limit(1).scalar_subquery()
    query = select(capture_sessions).where(
        capture_sessions.c.organization_id == LOCAL_ORG, latest.is_(True)
    ).order_by(capture_sessions.c.created_at.desc(), capture_sessions.c.id).limit(limit)
    with settings_of(request).engine.connect() as connection:
        return [dict(row) for row in connection.execute(query).mappings()]


@router.get("/videos", response_model=list[VideoView])
def list_videos(request: Request, limit: PageSize = 50):
    latest = select(consents.c.granted).where(
        consents.c.organization_id == videos.c.organization_id, consents.c.athlete_id == videos.c.athlete_id
    ).order_by(consents.c.created_at.desc(), consents.c.id.desc()).limit(1).scalar_subquery()
    query = select(videos, media_assets.c.size_bytes).join(media_assets, and_(
        media_assets.c.organization_id == videos.c.organization_id, media_assets.c.video_id == videos.c.id
    )).where(videos.c.organization_id == LOCAL_ORG, videos.c.withdrawn_at.is_(None), latest.is_(True)
    ).order_by(videos.c.created_at.desc()).limit(limit)
    with settings_of(request).engine.connect() as connection:
        return [dict(row) for row in connection.execute(query).mappings()]


@router.get("/videos/{video_id}", response_model=VideoView)
def get_video(video_id: UUID, request: Request):
    with settings_of(request).engine.connect() as connection:
        return permitted_video(connection, video_id)


def file_response(settings, key, content_type, filename):
    try:
        target = storage_path(settings, key)
    except StorageError as error:
        raise Problem(404, "not_found", "File non disponibile") from error
    if not target.is_file():
        raise Problem(404, "not_found", "File non disponibile")
    return FileResponse(target, media_type=content_type, filename=filename,
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/videos/{video_id}/download", response_class=FileResponse)
def download_video(video_id: UUID, request: Request, inline: bool = False):
    settings = settings_of(request)
    with settings.engine.connect() as connection:
        video = permitted_video(connection, video_id)
    suffix = ".mp4" if video["content_type"] == "video/mp4" else ".mov"
    response = file_response(settings, video["storage_key"], video["content_type"], f"{video_id}{suffix}")
    if inline:
        response.headers["Content-Disposition"] = f'inline; filename="{video_id}{suffix}"'
    return response


def cancel_video_jobs(connection, predicate):
    base = (analysis_jobs.c.organization_id == LOCAL_ORG, predicate)
    connection.execute(update(analysis_jobs).where(*base, analysis_jobs.c.state == "queued")
                       .values(state="cancelled", cancel_requested=True, finished_at=func.now()))
    connection.execute(update(analysis_jobs).where(*base, analysis_jobs.c.state == "running")
                       .values(cancel_requested=True))


@router.delete("/videos/{video_id}", status_code=204)
def withdraw_video(video_id: UUID, request: Request):
    with settings_of(request).engine.begin() as connection:
        lock_organization(connection)
        video = require_row(connection, videos, video_id)
        if video["withdrawn_at"] is None:
            connection.execute(update(videos).where(scoped(videos, video_id))
                               .values(withdrawn_at=func.clock_timestamp()))
            cancel_video_jobs(connection, analysis_jobs.c.video_id == video_id)
            revoke_for_video(connection, video_id)
            audit(connection, "video.withdrawn", video_id)


@router.post("/analyses", status_code=202, response_model=JobView)
def start_analysis(body: AnalysisInput, request: Request, response: Response,
                   idempotency_key: Annotated[str | None, Header(min_length=1, max_length=128)] = None):
    with settings_of(request).engine.begin() as connection:
        configuration = body.model_dump(mode="json", exclude={"video_id"})
        if configuration["apparatus"] is None:
            del configuration["apparatus"]
        job = enqueue(connection, body.video_id, configuration, idempotency_key)
    response.headers["Location"] = f"/api/v1/analyses/{job['id']}"
    return job


@router.get("/analyses", response_model=list[JobView])
def analysis_history(request: Request, limit: PageSize = 50):
    latest = select(consents.c.granted).where(
        consents.c.organization_id == videos.c.organization_id, consents.c.athlete_id == videos.c.athlete_id
    ).order_by(consents.c.created_at.desc(), consents.c.id.desc()).limit(1).scalar_subquery()
    query = select(analysis_jobs).join(videos, and_(
        analysis_jobs.c.organization_id == videos.c.organization_id, analysis_jobs.c.video_id == videos.c.id
    )).where(analysis_jobs.c.organization_id == LOCAL_ORG, videos.c.withdrawn_at.is_(None),
             latest.is_(True)).order_by(analysis_jobs.c.created_at.desc()).limit(limit)
    with settings_of(request).engine.connect() as connection:
        return [dict(row) for row in connection.execute(query).mappings()]


def read_job(settings, job_id):
    with settings.engine.connect() as connection:
        return job_access(connection, job_id)


@router.get("/analyses/{job_id}", response_model=JobView)
def analysis_status(job_id: UUID, request: Request):
    return read_job(settings_of(request), job_id)


@router.post("/analyses/{job_id}/cancel", response_model=JobView)
def cancel_analysis(job_id: UUID, request: Request):
    with settings_of(request).engine.begin() as connection:
        job = request_cancel(connection, job_access(connection, job_id, locked=True))
        audit(connection, "analysis.cancel_requested", job_id)
        return job


@router.get("/analyses/{job_id}/runs", response_model=list[RunView])
def analysis_runs_history(job_id: UUID, request: Request):
    with settings_of(request).engine.connect() as connection:
        job_access(connection, job_id)
        return job_runs(connection, job_id)


@router.get("/analyses/{job_id}/results", response_model=ResultView)
def analysis_results(job_id: UUID, request: Request):
    with settings_of(request).engine.connect() as connection:
        job = job_access(connection, job_id)
        runs = job_runs(connection, job_id, limit=1)
        run = runs[0] if runs else None
        artifacts = run_artifacts(connection, run["id"]) if job["state"] == "completed" and run else []
        return {"job": job, "run": run, "artifacts": artifacts}


@router.get("/analyses/{job_id}/artifacts/{artifact_id}", response_class=FileResponse)
def download_artifact(job_id: UUID, artifact_id: UUID, request: Request, inline: bool = False):
    settings = settings_of(request)
    with settings.engine.connect() as connection:
        job = job_access(connection, job_id)
        query = select(pose_artifacts).join(analysis_runs, and_(
            pose_artifacts.c.run_id == analysis_runs.c.id,
            pose_artifacts.c.organization_id == analysis_runs.c.organization_id
        )).where(scoped(pose_artifacts, artifact_id), analysis_runs.c.job_id == job_id,
                 analysis_runs.c.state == "completed")
        artifact = get_row(connection, query) if job["state"] == "completed" else None
    if artifact is None:
        raise Problem(404, "not_found", "Artefatto non disponibile")
    if artifact["kind"] == "landmarks":
        return export_response(settings, job_id, artifact["run_id"], "parquet", ["parquet"], False)
    filename, content_type = ARTIFACTS[artifact["kind"]]
    response = file_response(settings, artifact["storage_key"], content_type, filename)
    if inline and artifact["kind"] in {"clean", "overlay"}:
        response.headers["Content-Disposition"] = f'inline; filename="{filename}"'
    return response


@socket_router.websocket("/ws/analyses/{job_id}")
async def analysis_socket(websocket: WebSocket, job_id: UUID):
    settings = settings_of(websocket)
    if not peer_allowed(websocket, settings):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    previous = None
    try:
        while True:
            job = await run_in_threadpool(read_job, settings, job_id)
            snapshot = JobView.model_validate(job).model_dump(mode="json")
            # Heartbeats are available via REST; avoid a noisy WS message on each heartbeat.
            state = snapshot["state"], snapshot["cancel_requested"]
            if state != previous:
                await websocket.send_json(snapshot)
                previous = state
            if snapshot["state"] not in {"queued", "running"}:
                await websocket.close()
                return
            try:
                message = await asyncio.wait_for(websocket.receive(), timeout=1)
                if message["type"] == "websocket.disconnect":
                    return
                await websocket.close(code=1003)
                return
            except TimeoutError:
                pass
    except Problem:
        await websocket.close(code=1008)
    except (SQLAlchemyError, DatabaseConfigurationError):
        await websocket.close(code=1011)
    except WebSocketDisconnect:
        return
