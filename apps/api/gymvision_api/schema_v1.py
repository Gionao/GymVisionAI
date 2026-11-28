"""Frozen PostgreSQL schema for the initial persistence revision."""
from uuid import UUID, uuid4

from sqlalchemy import (BigInteger, Boolean, CheckConstraint, Column, DateTime,
                        ForeignKey, ForeignKeyConstraint, Index, Integer, MetaData,
                        String, Table, UniqueConstraint, Uuid, func, text)
from sqlalchemy.dialects.postgresql import JSONB

LOCAL_ORG = UUID("00000000-0000-4000-8000-000000000001")
SCHEMAS = ("iam", "athletes", "capture", "media", "analysis", "ml", "audit")
metadata = MetaData(naming_convention={
    "ix": "ix_%(table_name)s_%(column_0_name)s", "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s", "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
})


def identity():
    return Column("id", Uuid, primary_key=True, default=uuid4)


def timestamp(name="created_at", *, default=True):
    return Column(name, DateTime(timezone=True), nullable=not default,
                  server_default=func.now() if default else None)


def org_table(schema, name, *fields):
    return Table(name, metadata, identity(),
                 Column("organization_id", Uuid, ForeignKey("iam.organizations.id"), nullable=False),
                 timestamp(), *fields, UniqueConstraint("organization_id", "id"), schema=schema)


def reference(column, table):
    return ForeignKeyConstraint(["organization_id", column],
                                [f"{table}.organization_id", f"{table}.id"])


organizations = Table("organizations", metadata, identity(), timestamp(),
                      Column("slug", String(64), nullable=False, unique=True), schema="iam")
athletes = org_table(
    "athletes", "athletes", Column("pseudonym", String(80), nullable=False),
    Column("external_system", String(64)), Column("external_id", String(128)),
    UniqueConstraint("organization_id", "pseudonym"),
    UniqueConstraint("organization_id", "external_system", "external_id"),
    CheckConstraint("(external_system IS NULL) = (external_id IS NULL)", name="external_pair"))
consents = org_table(
    "athletes", "consents", Column("athlete_id", Uuid, nullable=False),
    Column("granted", Boolean, nullable=False),
    reference("athlete_id", "athletes.athletes"))
Index("ix_consent_latest", consents.c.organization_id, consents.c.athlete_id, consents.c.created_at.desc())

cameras = org_table(
    "capture", "cameras", Column("label", String(80), nullable=False),
    Column("kind", String(24), nullable=False), Column("enabled", Boolean, nullable=False),
    UniqueConstraint("organization_id", "label"),
    CheckConstraint("kind IN ('usb','integrated','virtual','capture_card','ip','iphone','rtmp')", name="kind"))
capture_sessions = org_table(
    "capture", "capture_sessions", Column("camera_id", Uuid, nullable=False),
    Column("athlete_id", Uuid, nullable=False), timestamp("ended_at", default=False),
    reference("camera_id", "capture.cameras"), reference("athlete_id", "athletes.athletes"))
videos = org_table(
    "media", "videos", Column("athlete_id", Uuid, nullable=False),
    Column("capture_session_id", Uuid), Column("sha256", String(64), nullable=False),
    Column("media_metadata", JSONB, nullable=False), timestamp("withdrawn_at", default=False),
    UniqueConstraint("organization_id", "athlete_id", "sha256"),
    reference("athlete_id", "athletes.athletes"), reference("capture_session_id", "capture.capture_sessions"))
media_assets = org_table(
    "media", "media_assets", Column("video_id", Uuid, nullable=False),
    Column("storage_key", String(255), nullable=False, unique=True),
    Column("size_bytes", BigInteger, nullable=False), Column("content_type", String(80), nullable=False),
    UniqueConstraint("organization_id", "video_id"),
    CheckConstraint("size_bytes > 0", name="positive_size"), reference("video_id", "media.videos"))

models = Table("models", metadata, Column("id", String(64), primary_key=True), timestamp(), schema="ml")
model_versions = Table(
    "model_versions", metadata, identity(), timestamp(),
    Column("model_id", ForeignKey("ml.models.id"), nullable=False),
    Column("version", String(40), nullable=False), Column("registry", JSONB, nullable=False),
    UniqueConstraint("model_id", "version"), schema="ml")
datasets = org_table("ml", "datasets", Column("label", String(120), nullable=False),
                     UniqueConstraint("organization_id", "label"))
dataset_versions = org_table(
    "ml", "dataset_versions", Column("dataset_id", Uuid, nullable=False),
    Column("version", String(40), nullable=False), Column("metadata", JSONB, nullable=False),
    reference("dataset_id", "ml.datasets"), UniqueConstraint("organization_id", "dataset_id", "version"))
evaluations = org_table(
    "ml", "evaluations", Column("dataset_version_id", Uuid, nullable=False),
    Column("model_version_id", Uuid, ForeignKey("ml.model_versions.id"), nullable=False),
    Column("metrics", JSONB, nullable=False), reference("dataset_version_id", "ml.dataset_versions"))

STATES = ("queued", "running", "completed", "failed", "cancelled", "interrupted")
STATE_SQL = "state IN (" + ",".join(f"'{state}'" for state in STATES) + ")"
analysis_jobs = org_table(
    "analysis", "analysis_jobs", Column("video_id", Uuid, nullable=False),
    Column("model_version_id", Uuid, ForeignKey("ml.model_versions.id"), nullable=False),
    Column("configuration", JSONB, nullable=False), Column("fingerprint", String(64), nullable=False),
    Column("state", String(12), nullable=False), Column("cancel_requested", Boolean, nullable=False,
                                                       server_default=text("false")),
    Column("lease", Uuid), timestamp("heartbeat_at", default=False), timestamp("finished_at", default=False),
    CheckConstraint(STATE_SQL, name="state"),
    CheckConstraint("(state = 'running') = (lease IS NOT NULL AND heartbeat_at IS NOT NULL)", name="lease"),
    CheckConstraint("(state IN ('queued','running')) = (finished_at IS NULL)", name="finished"),
    reference("video_id", "media.videos"))
Index("ix_jobs_queue", analysis_jobs.c.state, analysis_jobs.c.created_at, analysis_jobs.c.id)
Index("ix_jobs_heartbeat", analysis_jobs.c.heartbeat_at,
      postgresql_where=analysis_jobs.c.state == "running")
Index("uq_jobs_active_fingerprint", analysis_jobs.c.organization_id, analysis_jobs.c.fingerprint,
      unique=True, postgresql_where=analysis_jobs.c.state.in_(("queued", "running", "completed")))
idempotency_keys = org_table(
    "analysis", "idempotency_keys", Column("job_id", Uuid, nullable=False),
    Column("key", String(128), nullable=False), Column("fingerprint", String(64), nullable=False),
    UniqueConstraint("organization_id", "key"), reference("job_id", "analysis.analysis_jobs"))
analysis_runs = org_table(
    "analysis", "analysis_runs", Column("job_id", Uuid, nullable=False),
    Column("video_sha256", String(64), nullable=False), Column("code_version", String(80), nullable=False),
    Column("model_version_id", Uuid, ForeignKey("ml.model_versions.id"), nullable=False),
    Column("configuration", JSONB, nullable=False), Column("state", String(12), nullable=False),
    Column("schema_id", String(120)), Column("runtime", JSONB), Column("error_code", String(80)),
    timestamp("finished_at", default=False), Column("duration_ms", BigInteger),
    CheckConstraint(STATE_SQL, name="state"), reference("job_id", "analysis.analysis_jobs"))
Index("ix_runs_job", analysis_runs.c.organization_id, analysis_runs.c.job_id, analysis_runs.c.created_at.desc())
performances = org_table(
    "analysis", "performances", Column("run_id", Uuid, nullable=False),
    Column("athlete_id", Uuid, nullable=False), Column("label", String(120)),
    reference("run_id", "analysis.analysis_runs"), reference("athlete_id", "athletes.athletes"))
pose_artifacts = org_table(
    "analysis", "pose_artifacts", Column("run_id", Uuid, nullable=False),
    Column("kind", String(24), nullable=False), Column("storage_key", String(255), nullable=False, unique=True),
    Column("sha256", String(64), nullable=False), Column("size_bytes", BigInteger, nullable=False),
    UniqueConstraint("organization_id", "run_id", "kind"), reference("run_id", "analysis.analysis_runs"),
    CheckConstraint("kind IN ('landmarks','overlay','mapping')", name="kind"),
    CheckConstraint("size_bytes > 0", name="positive_size"))

audit_logs = org_table(
    "audit", "audit_logs", Column("action", String(80), nullable=False),
    Column("resource_id", Uuid, nullable=False))
Index("ix_audit_org_time", audit_logs.c.organization_id, audit_logs.c.created_at.desc())
Index("ix_videos_org_date", videos.c.organization_id, videos.c.created_at.desc())
