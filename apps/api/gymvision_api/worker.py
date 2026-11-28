"""Local single-slot PostgreSQL worker with fenced, persistent attempts."""
import argparse
from datetime import datetime, timezone
import json
import logging
import os
import subprocess
from time import monotonic, sleep
from uuid import uuid4

from sqlalchemy import func, insert, select, text, update

from .database import ROOT, BackendSettings
from .repository import audit, get_row, latest_consent, lock_organization, video_access
from .schema_v1 import analysis_jobs, analysis_runs, performances, pose_artifacts
from .storage import ARTIFACTS, describe_artifact, storage_path

LOGGER = logging.getLogger(__name__)
WORKER_LOCK = 736184205
MODEL_ARGUMENT = {"mediapipe-pose-lite": "lite", "mediapipe-pose-full": "full",
                  "mediapipe-holistic-legacy": "holistic"}


class WorkerBusy(RuntimeError):
    pass


def terminal_values(state):
    return {"state": state, "lease": None, "heartbeat_at": None, "finished_at": func.clock_timestamp()}


def close_run(connection, run_id, state, error_code=None, **extra):
    run = get_row(connection, select(analysis_runs.c.created_at).where(analysis_runs.c.id == run_id))
    if run is None:
        return
    finished = datetime.now(timezone.utc)
    duration = max(0, round((finished - run["created_at"]).total_seconds() * 1000))
    connection.execute(update(analysis_runs).where(analysis_runs.c.id == run_id).values(
        state=state, finished_at=finished, duration_ms=duration, error_code=error_code, **extra))


def recover(connection):
    # The caller acquired the dedicated session lock. Previous lease owners cannot publish.
    rows = connection.execute(select(analysis_jobs).where(
        analysis_jobs.c.state == "running").with_for_update()).mappings()
    for job in rows:
        state = "cancelled" if job["cancel_requested"] else "interrupted"
        close_run(connection, job["lease"], state, "worker_interrupted" if state == "interrupted" else None)
        connection.execute(update(analysis_jobs).where(analysis_jobs.c.id == job["id"])
                           .values(**terminal_values(state)))
        audit(connection, f"analysis.{state}", job["id"], job["organization_id"])


def claim(connection, code_version):
    job = get_row(connection, select(analysis_jobs).where(analysis_jobs.c.state == "queued").order_by(
        analysis_jobs.c.created_at, analysis_jobs.c.id).with_for_update(skip_locked=True).limit(1))
    if job is None:
        return None
    organization_id = job["organization_id"]
    video = video_access(connection, job["video_id"], organization_id)
    if video is None or not latest_consent(connection, video["athlete_id"], organization_id):
        connection.execute(update(analysis_jobs).where(analysis_jobs.c.id == job["id"])
                           .values(**terminal_values("cancelled"), cancel_requested=True))
        audit(connection, "analysis.cancelled", job["id"], organization_id)
        return None
    lease = uuid4()
    connection.execute(update(analysis_jobs).where(analysis_jobs.c.id == job["id"]).values(
        state="running", lease=lease, heartbeat_at=func.clock_timestamp()))
    connection.execute(insert(analysis_runs).values(
        id=lease, organization_id=organization_id, job_id=job["id"], video_sha256=video["sha256"],
        model_version_id=job["model_version_id"], code_version=code_version,
        configuration=job["configuration"], state="running"))
    audit(connection, "analysis.running", job["id"], organization_id)
    return job | {"lease": lease, "video": video}


def lease_filter(job):
    return (analysis_jobs.c.id == job["id"], analysis_jobs.c.organization_id == job["organization_id"],
            analysis_jobs.c.state == "running", analysis_jobs.c.lease == job["lease"])


def should_stop(connection, job):
    row = get_row(connection, update(analysis_jobs).where(*lease_filter(job)).values(
        heartbeat_at=func.clock_timestamp()).returning(analysis_jobs.c.cancel_requested))
    return row is None or row["cancel_requested"]


def finish(connection, job, state, error_code=None, *, artifacts=(), schema_id=None, runtime=None):
    org = job["organization_id"]
    lock_organization(connection, org)
    current = get_row(connection, select(analysis_jobs).where(*lease_filter(job)).with_for_update())
    if current is None:
        return False
    video = video_access(connection, job["video_id"], org)
    if current["cancel_requested"] or video is None or not latest_consent(connection, video["athlete_id"], org):
        state, error_code = "cancelled", None
    if state == "completed":
        for artifact in artifacts:
            connection.execute(insert(pose_artifacts).values(
                organization_id=org, run_id=job["lease"], **artifact))
        connection.execute(insert(performances).values(
            organization_id=org, run_id=job["lease"], athlete_id=video["athlete_id"]))
    close_run(connection, job["lease"], state, error_code, schema_id=schema_id, runtime=runtime)
    connection.execute(update(analysis_jobs).where(*lease_filter(job)).values(**terminal_values(state)))
    audit(connection, f"analysis.{state}", job["id"], org)
    return state == "completed"


def code_version():
    override = os.environ.get("GYMVISION_CODE_VERSION")
    if override:
        return override[:80]
    try:
        return subprocess.check_output(["git", "-c", f"safe.directory={ROOT.as_posix()}",
                                        "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                       stderr=subprocess.DEVNULL, timeout=5).strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def pose_command(settings, configuration, source, output):
    command = [str(settings.pose_python), "-m", "pose_tracking", str(source), str(output),
               "--ffprobe", settings.ffprobe, "--model", MODEL_ARGUMENT[configuration["model_id"]],
               "--profile", configuration["profile"], "--device", configuration["requested_device"],
               "--max-edge", str(configuration["max_edge"])]
    if configuration["allow_cpu_fallback"]:
        command.append("--allow-cpu-fallback")
    if configuration["roi"] is not None:
        command.extend(["--roi", *(str(value) for value in configuration["roi"])])
    if configuration["smoothing_alpha"] is not None:
        command.extend(["--smoothing-alpha", str(configuration["smoothing_alpha"])])
    for index in configuration["reset_frames"]:
        command.extend(["--reset-frame", str(index)])
    return command


def execute(settings, connection, job):
    key = f"runs/{job['lease']}"
    output = storage_path(settings, key)
    output.parent.mkdir(parents=True, exist_ok=True)
    source = storage_path(settings, job["video"]["storage_key"])
    deadline = monotonic() + 7200
    with connection.begin():
        if should_stop(connection, job):
            return "cancelled", None, {}
    child_environment = os.environ.copy()
    child_environment.pop("GYMVISION_DB_PASSWORD", None)
    with subprocess.Popen(pose_command(settings, job["configuration"], source, output), cwd=ROOT,
                          env=child_environment, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL) as process:
        try:
            while process.poll() is None:
                with connection.begin():
                    cancelled = should_stop(connection, job)
                if cancelled:
                    return "cancelled", None, {}
                if monotonic() >= deadline:
                    return "failed", "analysis_timeout", {}
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    continue
            if process.returncode:
                LOGGER.warning("Pose process exited with %d for job %s", process.returncode, job["id"])
                return "failed", "pose_process_failed", {}
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
    with storage_path(settings, f"{key}/mapping.json").open(encoding="utf-8") as handle:
        detail = json.load(handle)
    if detail["mapping"]["video_id"] != job["video"]["sha256"]:
        return "failed", "source_checksum_changed", {}
    artifacts = [describe_artifact(settings, f"{key}/{filename}", kind)
                 for kind, (filename, _) in ARTIFACTS.items()]
    return "completed", None, {"artifacts": artifacts, "schema_id": detail["schema_id"],
                               "runtime": detail["model"]}


def run_worker(settings, *, once=False, executor=execute):
    version = code_version()
    # Commit transaction boundaries while retaining the session-level lock on this connection.
    with settings.engine.connect() as connection:
        locked = connection.execute(text("SELECT pg_try_advisory_lock(:key)"),
                                    {"key": WORKER_LOCK}).scalar_one()
        connection.commit()
        if not locked:
            raise WorkerBusy("Another GymVision worker already holds the local slot")
        try:
            with connection.begin():
                recover(connection)
            while True:
                with connection.begin():
                    job = claim(connection, version)
                if job is not None:
                    try:
                        state, error_code, details = executor(settings, connection, job)
                    except (OSError, KeyError, ValueError, subprocess.SubprocessError):
                        LOGGER.warning("Analysis attempt failed: %s", job["id"])
                        state, error_code, details = "failed", "analysis_io_failed", {}
                    with connection.begin():
                        finish(connection, job, state, error_code, **details)
                if once:
                    return
                if job is None:
                    sleep(1)
        finally:
            # Closing a pooled connection would otherwise leave its session lock active.
            if not connection.invalidated:
                try:
                    connection.rollback()
                    connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": WORKER_LOCK})
                    connection.commit()
                except Exception:
                    connection.invalidate()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        run_worker(BackendSettings.load(), once=args.once)
    except WorkerBusy as error:
        LOGGER.error("%s", error)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
