"""Local consent-scoped dataset versions and annotation hand-offs."""
from hashlib import sha256
import json
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import Field, StringConstraints
from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, Uuid, func, insert, select, update
from sqlalchemy.dialects.postgresql import JSONB, insert as pg_insert

from .contracts import Input
from .repository import Problem, audit, get_row, lock_organization, permitted_video, require_row, scoped
from .schema_v1 import LOCAL_ORG, consents

router = APIRouter(prefix="/api/v1")
metadata = MetaData()
versions = Table(
    "dataset_versions", metadata, Column("id", Uuid, primary_key=True), Column("organization_id", Uuid),
    Column("name", String), Column("version", Integer), Column("manifest", JSONB),
    Column("sha256", String), Column("created_at", DateTime(timezone=True)),
    Column("revoked_at", DateTime(timezone=True)), Column("deletion_confirmed_at", DateTime(timezone=True)),
    schema="media",
)
training_revocations = Table(
    "training_revocations", metadata, Column("organization_id", Uuid, primary_key=True),
    Column("reference", Uuid, primary_key=True), schema="media",
)
DeletionScope = Literal["copies_verified"]
Taxon = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60,
                                        pattern=r"^[\w -]+$")]


class Entry(Input):
    video_id: UUID
    discipline: Literal["gam", "gaf", "trampoline", "other"]
    apparatus: Taxon
    element: Taxon
    level: Taxon | None = None
    view: Literal["front", "side", "back", "oblique", "other", "unknown"] = "unknown"
    camera: Taxon | None = None
    light: Literal["good", "uneven", "low", "unknown"] = "unknown"
    quality: Literal["good", "limited", "poor", "unknown"] = "unknown"
    occlusion: Literal["none", "partial", "heavy", "unknown"] = "unknown"
    origin: Literal["synthetic", "authorized_adult"]
    session_code: UUID | None = None
    gym_code: UUID | None = None
    training_authorization_ref: UUID | None = None


class DatasetInput(Input):
    name: Taxon
    entries: list[Entry] = Field(min_length=1, max_length=200)


class DeletionConfirmation(Input):
    confirmation: DeletionScope


def public_version(row):
    return {key: row[key] for key in (
        "id", "name", "version", "sha256", "created_at", "revoked_at", "deletion_confirmed_at"
    )} | {"entries": len(row["manifest"]["entries"])}


def revoke_rows(connection, condition):
    rows = connection.execute(update(versions).where(
        versions.c.organization_id == LOCAL_ORG, versions.c.revoked_at.is_(None), condition,
    ).values(revoked_at=func.clock_timestamp()).returning(versions.c.id)).scalars().all()
    for version_id in rows:
        audit(connection, "dataset.revoked", version_id)
    return rows


def revoke_for_video(connection, video_id):
    return revoke_rows(connection, versions.c.manifest["entries"].contains([{"video_id": str(video_id)}]))


def athlete_key(athlete_id):
    return sha256(f"gymvision-dataset-athlete-v1:{athlete_id}".encode()).hexdigest()


def revoke_for_athlete(connection, athlete_id):
    return revoke_rows(connection, versions.c.manifest["entries"].contains(
        [{"athlete_key": athlete_key(athlete_id)}]))


def manifest_entry(connection, entry):
    video = permitted_video(connection, entry.video_id)
    if entry.training_authorization_ref and connection.scalar(select(training_revocations.c.reference).where(
        training_revocations.c.organization_id == LOCAL_ORG,
        training_revocations.c.reference == entry.training_authorization_ref,
    )):
        raise Problem(409, "training_revoked", "Riferimento di autorizzazione training revocato")
    consent_id = connection.scalar(select(consents.c.id).where(
        consents.c.organization_id == LOCAL_ORG, consents.c.athlete_id == video["athlete_id"],
    ).order_by(consents.c.created_at.desc(), consents.c.id.desc()).limit(1))
    metadata = video["media_metadata"]
    details = entry.model_dump(mode="json", exclude={"training_authorization_ref"})
    return details | {
        "sha256": video["sha256"], "athlete_key": athlete_key(video["athlete_id"]),
        "width": metadata.get("width"), "height": metadata.get("height"),
        "fps": metadata.get("average_rate"), "rotation_ccw": metadata.get("rotation_ccw"),
        "authorization": {
            "analysis": True, "analysis_reference": str(consent_id), "training": entry.training_authorization_ref is not None,
            "training_reference": str(entry.training_authorization_ref) if entry.training_authorization_ref else None,
        },
    }


def manifest_digest(manifest):
    payload = json.dumps(manifest, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(payload.encode("utf8")).hexdigest()


@router.get("/datasets")
def list_versions(request: Request, limit: Annotated[int, Query(ge=1, le=200)] = 100):
    with request.app.state.backend.engine.connect() as connection:
        query = select(versions).where(versions.c.organization_id == LOCAL_ORG).order_by(
            versions.c.created_at.desc(), versions.c.id.desc()).limit(limit)
        return [public_version(row) for row in connection.execute(query).mappings()]


@router.post("/datasets", status_code=201)
def create_version(body: DatasetInput, request: Request):
    with request.app.state.backend.engine.begin() as connection:
        lock_organization(connection)
        entries = [manifest_entry(connection, entry) for entry in body.entries]
        if len({entry["sha256"] for entry in entries}) != len(entries):
            raise Problem(409, "duplicate_content", "Due filmati hanno lo stesso contenuto nella versione")
        entries.sort(key=lambda item: item["sha256"])
        manifest = {"schema_version": 1, "dataset": body.name, "entries": entries}
        checksum = manifest_digest(manifest)
        existing = get_row(connection, select(versions).where(
            versions.c.organization_id == LOCAL_ORG, versions.c.sha256 == checksum,
            versions.c.revoked_at.is_(None)))
        if existing:
            return public_version(existing)
        number = connection.scalar(select(func.coalesce(func.max(versions.c.version), 0)).where(
            versions.c.organization_id == LOCAL_ORG, versions.c.name == body.name)) + 1
        version_id = uuid4()
        row = get_row(connection, insert(versions).values(
            id=version_id, organization_id=LOCAL_ORG, name=body.name, version=number,
            manifest=manifest, sha256=checksum).returning(versions))
        audit(connection, "dataset.version_created", version_id)
        return public_version(row)


def visible_manifest(connection, version_id):
    row = require_row(connection, versions, version_id)
    if row["revoked_at"] is not None:
        raise Problem(409, "dataset_revoked", "Versione revocata")
    manifest = row["manifest"]
    for entry in manifest["entries"]:
        permitted_video(connection, UUID(entry["video_id"]))
    return row, manifest


@router.get("/datasets/{version_id}/manifest")
def download_manifest(version_id: UUID, request: Request,
                      format: Literal["json", "label-studio", "cvat"] = "json"):
    with request.app.state.backend.engine.begin() as connection:
        lock_organization(connection)
        row, manifest = visible_manifest(connection, version_id)
        base = str(request.base_url).rstrip("/")
        urls = [f"{base}/api/v1/datasets/{version_id}/media/{entry['video_id']}" for entry in manifest["entries"]]
        headers = {"Content-Disposition": f'attachment; filename="dataset-{version_id}.{"txt" if format == "cvat" else "json"}"'}
        if format == "cvat":
            return PlainTextResponse("\n".join(urls) + "\n", headers=headers)
        if format == "label-studio":
            return JSONResponse([{"data": {"video": url, "sha256": entry["sha256"]}}
                                 for url, entry in zip(urls, manifest["entries"], strict=True)], headers=headers)
        return JSONResponse({"version": row["version"], "sha256": row["sha256"], "manifest": manifest}, headers=headers)


@router.get("/datasets/{version_id}/media/{video_id}")
def version_media(version_id: UUID, video_id: UUID, request: Request):
    from .routes import file_response

    settings = request.app.state.backend
    with settings.engine.begin() as connection:
        lock_organization(connection)
        row = require_row(connection, versions, version_id)
        if row["revoked_at"] is not None:
            raise Problem(409, "dataset_revoked", "Versione revocata")
        if not any(entry["video_id"] == str(video_id) for entry in row["manifest"]["entries"]):
            raise Problem(404, "not_found", "Filmato non presente nella versione")
        video = permitted_video(connection, video_id)
        extension = ".mp4" if video["content_type"] == "video/mp4" else ".mov"
    response = file_response(settings, video["storage_key"], video["content_type"], f"{video_id}{extension}")
    response.headers["Content-Disposition"] = f'inline; filename="{video_id}{extension}"'
    return response


@router.post("/datasets/{version_id}/revoke")
def revoke_version(version_id: UUID, request: Request):
    with request.app.state.backend.engine.begin() as connection:
        lock_organization(connection)
        require_row(connection, versions, version_id)
        revoke_rows(connection, versions.c.id == version_id)
        return public_version(require_row(connection, versions, version_id))


@router.post("/datasets/training-authorizations/{reference}/revoke")
def revoke_training(reference: UUID, request: Request):
    with request.app.state.backend.engine.begin() as connection:
        lock_organization(connection)
        event = pg_insert(training_revocations).values(
            organization_id=LOCAL_ORG, reference=reference).on_conflict_do_nothing().returning(
                training_revocations.c.reference)
        if connection.scalar(event):
            audit(connection, "dataset.training_authorization_revoked", reference)
        affected = versions.c.manifest["entries"].contains(
            [{"authorization": {"training_reference": str(reference)}}])
        revoke_rows(connection, affected)
        rows = connection.execute(select(versions).where(
            versions.c.organization_id == LOCAL_ORG, affected)).mappings()
        return {"affected_versions": [public_version(row) for row in rows]}


@router.post("/datasets/{version_id}/deletion")
def confirm_deletion(version_id: UUID, body: DeletionConfirmation, request: Request):
    with request.app.state.backend.engine.begin() as connection:
        lock_organization(connection)
        row = require_row(connection, versions, version_id)
        if row["revoked_at"] is None:
            raise Problem(409, "dataset_active", "Revoca la versione prima di registrare la cancellazione")
        if row["deletion_confirmed_at"] is None:
            connection.execute(update(versions).where(scoped(versions, version_id)).values(
                deletion_confirmed_at=func.clock_timestamp()))
            audit(connection, "dataset.deletion_confirmed", version_id)
        return public_version(require_row(connection, versions, version_id))
