"""Integration against the dedicated GymVision Compose database only."""
import csv
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
import json
from zipfile import ZipFile
import os
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import insert, text
from sqlalchemy.exc import IntegrityError
from starlette.websockets import WebSocketDisconnect

from gymvision_api.database import BackendSettings
from gymvision_api.main import create_app
from gymvision_api.schema_v1 import LOCAL_ORG, athletes, consents, organizations
from gymvision_api.worker import WORKER_LOCK, WorkerBusy, claim, run_worker, should_stop

pytestmark = pytest.mark.skipif(os.environ.get("GYMVISION_POSTGRES_TESTS") != "1",
                                reason="Dedicated PostgreSQL integration not requested")
BINARY = {"content-type": "application/octet-stream"}


@pytest.fixture
def backend(tmp_path):
    settings = replace(BackendSettings.load(), storage=tmp_path / "storage", max_upload_bytes=1_000_000)
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8765",
                    client=("127.0.0.1", 45000)) as client:
        yield settings, client
    settings.engine.dispose()


def create_video(backend, tmp_path):
    from pose_tracking.test_pose_tracking import make_video

    _, client = backend
    athlete = client.post("/api/v1/athletes", json={
        "pseudonym": f"fixture-{uuid4()}", "adult_test": True}).json()["id"]
    source = tmp_path / "fixture.mov"
    make_video(source)
    query = {"filename": source.name, "athlete_id": athlete}
    assert client.post("/api/v1/videos", params=query, content=b"x", headers=BINARY).status_code == 409
    assert client.post(f"/api/v1/athletes/{athlete}/consents", json={"granted": True}).status_code == 201
    assert client.post("/api/v1/videos", params=query, content=b"x", headers=BINARY).status_code == 422
    original = source.read_bytes()
    uploaded = client.post("/api/v1/videos", params=query, content=original, headers=BINARY)
    assert uploaded.status_code == 201, uploaded.text
    repeated = client.post("/api/v1/videos", params=query, content=original, headers=BINARY)
    assert repeated.status_code == 200 and repeated.json()["id"] == uploaded.json()["id"]
    return athlete, uploaded.json()["id"], original


def enqueue(client, video, key=None, **extra):
    response = client.post("/api/v1/analyses", json={"video_id": video, **extra},
                           headers={"Idempotency-Key": key} if key else {})
    assert response.status_code == 202, response.text
    assert response.headers["Location"].endswith(response.json()["id"])
    return response.json()["id"]


def test_real_worker_api_download_socket_and_revocation(backend, tmp_path):
    import pyarrow.parquet as pq

    settings, client = backend
    assert client.get("/api/v1/health").json()["database"] == "ready"
    camera = client.post("/api/v1/cameras", json={"label": f"fixture-{uuid4()}", "kind": "virtual"})
    assert camera.status_code == 201
    camera_id = camera.json()["id"]
    assert client.put(f"/api/v1/cameras/{camera_id}", json={
        "label": camera.json()["label"], "kind": "virtual", "enabled": False}).json()["enabled"] is False
    athlete, video, original = create_video(backend, tmp_path)
    key = str(uuid4())
    options = dict(max_edge=320, requested_device="gpu", allow_cpu_fallback=True, apparatus="Trave")
    job = enqueue(client, video, key, **options)
    assert enqueue(client, video, **options) == job
    conflict = client.post("/api/v1/analyses", json={"video_id": video}, headers={"Idempotency-Key": key})
    assert conflict.status_code == 409
    run_worker(settings, once=True)
    result = client.get(f"/api/v1/analyses/{job}/results").json()
    assert result["job"]["state"] == "completed", result["run"]["error_code"]
    assert result["run"]["configuration"]["apparatus"] == "Trave"
    assert result["run"]["runtime"]["effective_device"] == "cpu"
    assert result["run"]["runtime"]["requested_device"] == "gpu"
    assert result["run"]["schema_id"] and result["run"]["duration_ms"] >= 0
    assert {item["kind"] for item in result["artifacts"]} == {"landmarks", "clean", "overlay", "mapping"}
    ranged = client.get(f"/api/v1/videos/{video}/download", headers={"range": "bytes=0-9"})
    assert ranged.status_code == 206 and ranged.content == original[:10]
    artifact = next(item for item in result["artifacts"] if item["kind"] == "landmarks")
    path = f"/api/v1/analyses/{job}/artifacts/{artifact['id']}"
    download = client.get(path)
    assert download.status_code == 200 and download.content.startswith(b"PAR1")
    assert download.headers["cache-control"] == "no-store"
    run = result["run"]["id"]
    replay = f"/api/v1/analyses/{job}/runs/{run}"
    assert client.get(f"/api/v1/videos/{video}/replays").json()[0]["id"] == run
    index = client.get(replay + "/replay").json()
    assert [pair[0] for pair in index["timing"]][:2] == ["0", "100"]
    frames = client.get(replay + "/replay/frames").json()
    assert all("nose" != point["name"] for point in frames[0]["landmarks"])
    for view in ("original", "clean", "annotated"):
        frame = client.get(replay + f"/replay/frame/2?view={view}")
        assert frame.content.startswith(b"\x89PNG"), frame.text if frame.status_code != 200 else ""
    response = client.get(replay + "/export", params=[("kinds", kind) for kind in
                          ("mp4", "json", "csv", "parquet", "report", "text")])
    assert response.status_code == 200, response.text if response.status_code != 200 else ""
    assert response.headers["x-checksum-sha256"] == sha256(response.content).hexdigest()
    with ZipFile(BytesIO(response.content)) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        for entry in manifest["files"]:
            assert sha256(bundle.read(entry["name"])).hexdigest() == entry["sha256"]
        portable = json.loads(bundle.read("landmark.json"))
        assert portable["frames"][0]["landmarks"] == frames[0]["landmarks"]
        csv_rows = list(csv.DictReader(bundle.read("landmark.csv").decode("utf8").splitlines()))
        assert all(record["name"] != "nose" for record in csv_rows)
        raw = pq.read_table(BytesIO(bundle.read("landmark.parquet"))).to_pylist()
        first = raw[0]["landmarks"][0]
        assert first == frames[0]["landmarks"][0]
        assert csv_rows[0]["source_pts"] == index["timing"][0][1]
        assert float(csv_rows[0]["x"]) == first["x"]
        assert float(csv_rows[0]["original_x"]) == first["original_x"]
        assert json.loads(bundle.read("prestazioni.json"))["performance"]["frames"] == len(frames)
    face_export = client.get(replay + "/export/json?include_face=true").json()
    assert any(point["name"] == "nose" for point in face_export["frames"][0]["landmarks"])
    socket_url = f"ws://127.0.0.1:8765/ws/analyses/{job}"
    with client.websocket_connect(socket_url, headers={"origin": "http://127.0.0.1:4271"}) as socket:
        assert socket.receive_json()["state"] == "completed"
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(socket_url, headers={"origin": "https://outside.invalid"}):
            pass
    assert client.get("/api/v1/analyses").json()[0]["id"] == job
    assert client.post(f"/api/v1/athletes/{athlete}/consents", json={"granted": False}).status_code == 201
    assert client.get(path).status_code == 409
    assert client.get(replay + "/replay").status_code == 409
    assert client.get(replay + "/export/json").status_code == 409
    assert video not in [item["id"] for item in client.get("/api/v1/videos").json()]
    assert client.delete(f"/api/v1/videos/{video}").status_code == 204


def test_lease_recovery_retry_cancel_and_single_slot(backend, tmp_path):
    settings, client = backend
    _, video, _ = create_video(backend, tmp_path)
    key = str(uuid4())
    interrupted = enqueue(client, video, key)
    with settings.engine.begin() as connection:
        stale = claim(connection, "synthetic-crash-test")
        assert str(stale["id"]) == interrupted
    run_worker(settings, once=True)
    detail = client.get(f"/api/v1/analyses/{interrupted}/results").json()
    assert detail["job"]["state"] == "interrupted"
    assert detail["run"]["error_code"] == "worker_interrupted"
    assert enqueue(client, video, key) == interrupted
    queued = enqueue(client, video)
    assert queued != interrupted
    assert client.post(f"/api/v1/analyses/{queued}/cancel").json()["state"] == "cancelled"
    running = enqueue(client, video)

    def cancel_executor(settings, connection, job):
        with connection.begin():
            assert not should_stop(connection, job)
        assert client.get(f"/api/v1/analyses/{running}").json()["heartbeat_at"]
        cancellation = client.post(f"/api/v1/analyses/{running}/cancel").json()
        assert cancellation["state"] == "running" and cancellation["cancel_requested"]
        with connection.begin():
            assert should_stop(connection, job)
        return "cancelled", None, {}

    run_worker(settings, once=True, executor=cancel_executor)
    assert client.get(f"/api/v1/analyses/{running}").json()["state"] == "cancelled"
    with settings.engine.connect() as connection:
        connection.execute(text("SELECT pg_advisory_lock(:key)"), {"key": WORKER_LOCK})
        try:
            with pytest.raises(WorkerBusy):
                run_worker(settings, once=True)
        finally:
            connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": WORKER_LOCK})


def test_foreign_organization_is_hidden_and_fk_rejects_cross_scope(backend):
    settings, client = backend
    org, athlete = uuid4(), uuid4()
    with settings.engine.begin() as connection:
        connection.execute(insert(organizations).values(id=org, slug=f"fixture-{org}"))
        connection.execute(insert(athletes).values(id=athlete, organization_id=org, pseudonym="fixture-other"))
    assert client.get(f"/api/v1/athletes/{athlete}/consents").status_code == 404
    assert str(athlete) not in [entry["id"] for entry in client.get("/api/v1/athletes").json()]
    with pytest.raises(IntegrityError), settings.engine.begin() as connection:
        connection.execute(insert(consents).values(
            organization_id=LOCAL_ORG, athlete_id=athlete, granted=True))

def test_live_recording_links_smartphone_session_and_observes_revocation(backend, tmp_path, monkeypatch):
    from time import perf_counter, sleep

    from live_capture.mobile import Pairing
    from live_capture.operator import BackendSettings as LiveSettings
    from live_capture.operator import Selection, consent_context, operator_app
    from live_capture.session import Session
    from live_capture.sources import SyntheticSource

    settings, client = backend
    monkeypatch.setattr(LiveSettings, "load", classmethod(lambda cls: settings))
    athlete = client.post("/api/v1/athletes", json={
        "pseudonym": f"fixture-live-{uuid4()}", "adult_test": True})
    assert athlete.status_code == 201
    athlete_id = athlete.json()["id"]
    camera = client.post("/api/v1/cameras", json={
        "label": f"fixture-live-{uuid4()}", "kind": "smartphone"})
    assert camera.status_code == 201
    camera_id = camera.json()["id"]
    consent_url = f"/api/v1/athletes/{athlete_id}/consents"
    assert client.post(consent_url, json={"granted": True}).status_code == 201

    def wait_for(condition):
        deadline = perf_counter() + 10
        while not condition():
            if perf_counter() >= deadline:
                pytest.fail(f"Live capture timed out: {session.status()}")
            sleep(0.02)

    selection = Selection(source="synthetic", athlete_id=athlete_id, camera_id=camera_id)
    session = Session()
    output = tmp_path / "live"
    pairing = Pairing()
    phone_origin = "https://mobile.invalid:8446"
    dashboard_origin = "http://127.0.0.1:4271"
    app = operator_app(session, pairing, 8016, output, None,
                       phone_origin=phone_origin, dashboard_origin=dashboard_origin)
    with TestClient(app, base_url="http://127.0.0.1:8016", client=("127.0.0.1", 45000)) as operator:
        headers = {"origin": dashboard_origin}
        assert operator.get("/sources", headers=headers).json()["mobile"] is True
        payload = {"source": "mobile", "athlete_id": athlete_id, "camera_id": camera_id}
        issue = operator.post("/pair", json=payload, headers=headers)
        assert issue.status_code == 200
        assert issue.headers["cache-control"] == "no-store"
        assert issue.json()["expires_in_seconds"] == pairing.lifetime_seconds
        url = issue.json()["url"]
        assert url.startswith(phone_origin + "/#")
        qr = operator.post("/qr", json={"url": url}, headers=headers)
        assert qr.status_code == 200 and qr.headers["content-type"] == "image/svg+xml"
        assert operator.post("/revoke", headers=headers).status_code == 200
        assert pairing.key is None
        session.start(SyntheticSource(), **consent_context(selection, {"smartphone"}))
        try:
            wait_for(lambda: session.count >= 3)
            capture_id = session.status()["capture_id"]
            listed = client.get("/api/v1/capture-sessions")
            assert listed.status_code == 200
            assert listed.headers["cache-control"] == "no-store"
            assert capture_id in [entry["id"] for entry in listed.json()]
            recording = operator.post("/record")
            assert recording.status_code == 200
            destination = output / recording.json()["artifact"]
            wait_for(lambda: session.consumers["record"].completed >= 6)
            assert operator.post("/consumers/record/stop").status_code == 200
            wait_for(lambda: (destination / "video-id.txt").exists())
            video_id = (destination / "video-id.txt").read_text(encoding="utf-8")
            download = client.get(f"/api/v1/videos/{video_id}/download")
            assert download.status_code == 200
            assert download.content == (destination / "original.mp4").read_bytes()
            assert client.post(consent_url, json={"granted": False}).status_code == 201
            wait_for(lambda: session.state == "consent_revoked")
            assert operator.get("/preview").status_code == 204
            assert capture_id not in [entry["id"] for entry in client.get("/api/v1/capture-sessions").json()]
            assert client.get(f"/api/v1/videos/{video_id}/download").status_code == 409
        finally:
            session.close()
            session.join()
    with settings.engine.connect() as connection:
        stored = connection.execute(text(
            "SELECT CAST(v.capture_session_id AS text), s.ended_at FROM media.videos v "
            "JOIN capture.capture_sessions s ON s.id = v.capture_session_id WHERE v.id = :id"
        ), {"id": video_id}).one()
    assert stored[0] == capture_id
    assert stored[1] is not None



def test_dataset_versions_dedup_and_revocation(backend, tmp_path):
    _, client = backend
    athlete, video, original = create_video(backend, tmp_path)
    reference = str(uuid4())
    name = "Corpus sintetico " + str(uuid4())
    base = dict(video_id=video, discipline="gam", apparatus="Corpo libero", element="Verticale", origin="synthetic")
    authorized = base | {"training_authorization_ref": reference}
    body = {"name": name, "entries": [authorized]}
    first = client.post("/api/v1/datasets", json=body)
    assert first.status_code == 201, first.text
    version = first.json()
    repeated = client.post("/api/v1/datasets", json=body)
    assert repeated.json()["id"] == version["id"]
    assert client.post("/api/v1/datasets", json=body | {"entries": [authorized, authorized]}).status_code == 409
    path = f"/api/v1/datasets/{version['id']}"
    download = client.get(path + "/manifest").json()
    manifest = download["manifest"]
    assert manifest["entries"][0]["athlete_key"] != athlete
    assert manifest["entries"][0]["authorization"]["training"] is True
    digest = sha256(json.dumps(manifest, sort_keys=True, ensure_ascii=False,
                              separators=(",", ":")).encode()).hexdigest()
    assert digest == download["sha256"] == version["sha256"]
    cvat = client.get(path + "/manifest?format=cvat").text.strip()
    label_studio = client.get(path + "/manifest?format=label-studio").json()
    assert label_studio[0]["data"]["video"] == cvat
    assert client.get(cvat).content == original
    assert client.post(path + "/deletion", json={"confirmation": "copies_verified"}).status_code == 409
    revoked = client.post(f"/api/v1/datasets/training-authorizations/{reference}/revoke")
    assert revoked.json()["affected_versions"][0]["id"] == version["id"]
    assert client.get(cvat).status_code == 409
    assert client.get(path + "/manifest").status_code == 409
    assert client.post("/api/v1/datasets", json=body).status_code == 409
    assert client.post(path + "/deletion", json={"confirmation": "copies_verified"}).json()["deletion_confirmed_at"]
    active = client.post("/api/v1/datasets", json=body | {"entries": [base]}).json()
    assert active["version"] == 2
    active_path = f"/api/v1/datasets/{active['id']}"
    assert client.get(active_path + "/manifest").json()["manifest"]["entries"][0]["authorization"]["training"] is False
    consent_url = f"/api/v1/athletes/{athlete}/consents"
    assert client.post(consent_url, json={"granted": False}).status_code == 201
    assert client.post(consent_url, json={"granted": True}).status_code == 201
    assert client.get(active_path + "/manifest").status_code == 409
    records = client.get("/api/v1/experiments").json()
    assert len(records) == 3
    assert all(record["corpus"] == records[0]["corpus"] for record in records)
    assert all(record["fixtures"]["illustration"]["diagnostics"]["accuracy"] is None for record in records)
