"""Organization-scoped SQLAlchemy queries shared by API and worker."""
from hashlib import sha256
import json
from uuid import uuid4

from sqlalchemy import and_, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from .database import ROOT
from .schema_v1 import (LOCAL_ORG, analysis_jobs, analysis_runs, athletes, audit_logs, consents,
                        idempotency_keys, media_assets, model_versions, models, organizations,
                        pose_artifacts, videos)


class Problem(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


def get_row(connection, query):
    row = connection.execute(query).mappings().first()
    return dict(row) if row is not None else None


def scoped(table, resource_id, organization_id=LOCAL_ORG):
    return and_(table.c.id == resource_id, table.c.organization_id == organization_id)


def lock_organization(connection, organization_id=LOCAL_ORG):
    return connection.execute(select(organizations.c.id).where(
        organizations.c.id == organization_id).with_for_update()).scalar_one()


def audit(connection, action, resource_id, organization_id=LOCAL_ORG):
    connection.execute(insert(audit_logs).values(
        organization_id=organization_id, action=action, resource_id=resource_id))


def require_row(connection, table, resource_id):
    row = get_row(connection, select(table).where(scoped(table, resource_id)))
    if row is None:
        raise Problem(404, "not_found", "Risorsa non disponibile")
    return row


def latest_consent(connection, athlete_id, organization_id=LOCAL_ORG):
    return connection.execute(select(consents.c.granted).where(
        consents.c.organization_id == organization_id, consents.c.athlete_id == athlete_id
    ).order_by(consents.c.created_at.desc(), consents.c.id.desc()).limit(1)).scalar() is True


def require_consent(connection, athlete_id):
    if not latest_consent(connection, athlete_id):
        raise Problem(409, "consent_required", "Serve un consenso attivo per l’analisi")


def registry_entries():
    return [entry for entry in json.loads((ROOT / "ai/model_registry.json").read_text(encoding="utf-8"))
            if entry["status"] == "integrated"]


def register_model(connection, model_id, profile):
    entry = next((entry for entry in registry_entries()
                  if entry["id"] == model_id and profile in entry["profiles"]), None)
    if entry is None:
        raise Problem(422, "invalid_model_profile", "Modello e profilo incompatibili")
    connection.execute(pg_insert(models).values(id=model_id).on_conflict_do_nothing())
    connection.execute(pg_insert(model_versions).values(
        model_id=model_id, version=entry["version"], registry=entry).on_conflict_do_nothing())
    return connection.execute(select(model_versions.c.id).where(
        model_versions.c.model_id == model_id, model_versions.c.version == entry["version"])).scalar_one()


def video_access(connection, video_id, organization_id=LOCAL_ORG):
    query = select(videos, media_assets.c.storage_key, media_assets.c.content_type,
                   media_assets.c.size_bytes).join(media_assets, and_(
        media_assets.c.video_id == videos.c.id,
        media_assets.c.organization_id == videos.c.organization_id))
    return get_row(connection, query.where(scoped(videos, video_id, organization_id),
                                           videos.c.withdrawn_at.is_(None)))


def permitted_video(connection, video_id):
    video = video_access(connection, video_id)
    if video is None:
        raise Problem(404, "not_found", "Video non disponibile")
    require_consent(connection, video["athlete_id"])
    return video


def enqueue(connection, video_id, configuration, key):
    lock_organization(connection)
    video = permitted_video(connection, video_id)
    version_id = register_model(connection, configuration["model_id"], configuration["profile"])
    payload = [str(video_id), video["sha256"], str(version_id), configuration]
    fingerprint = sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if key:
        previous = get_row(connection, select(idempotency_keys).where(
            idempotency_keys.c.organization_id == LOCAL_ORG, idempotency_keys.c.key == key))
        if previous:
            if previous["fingerprint"] != fingerprint:
                raise Problem(409, "idempotency_conflict", "Chiave di idempotenza già associata a un'altra richiesta")
            return require_row(connection, analysis_jobs, previous["job_id"])
    existing = get_row(connection, select(analysis_jobs).where(
        analysis_jobs.c.organization_id == LOCAL_ORG, analysis_jobs.c.fingerprint == fingerprint,
        analysis_jobs.c.state.in_(("queued", "running", "completed"))))
    if existing is None:
        existing = get_row(connection, insert(analysis_jobs).values(
            id=uuid4(), organization_id=LOCAL_ORG, video_id=video_id, model_version_id=version_id,
            configuration=configuration, fingerprint=fingerprint, state="queued").returning(analysis_jobs))
        audit(connection, "analysis.queued", existing["id"])
    if key:
        connection.execute(insert(idempotency_keys).values(
            organization_id=LOCAL_ORG, key=key, fingerprint=fingerprint, job_id=existing["id"]))
    return existing


def request_cancel(connection, job):
    if job["state"] == "queued":
        changes = {"state": "cancelled", "finished_at": func.now(), "cancel_requested": True}
    elif job["state"] == "running":
        changes = {"cancel_requested": True}
    else:
        return job
    return get_row(connection, update(analysis_jobs).where(
        scoped(analysis_jobs, job["id"])).values(**changes).returning(analysis_jobs))


def job_access(connection, job_id, *, locked=False):
    query = select(analysis_jobs).where(scoped(analysis_jobs, job_id))
    job = get_row(connection, query.with_for_update() if locked else query)
    if job is None:
        raise Problem(404, "not_found", "Analisi non disponibile")
    permitted_video(connection, job["video_id"])
    return job


def job_runs(connection, job_id, limit=100):
    return [dict(row) for row in connection.execute(select(analysis_runs).where(
        analysis_runs.c.organization_id == LOCAL_ORG, analysis_runs.c.job_id == job_id
    ).order_by(analysis_runs.c.created_at.desc()).limit(limit)).mappings()]


def run_artifacts(connection, run_id):
    return [dict(row) for row in connection.execute(select(pose_artifacts).where(
        pose_artifacts.c.organization_id == LOCAL_ORG, pose_artifacts.c.run_id == run_id
    ).order_by(pose_artifacts.c.kind)).mappings()]
