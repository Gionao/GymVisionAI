"""Local access and persistence contracts without a configured database."""
from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.schema import CreateTable
from sqlalchemy.dialects import postgresql
from starlette.websockets import WebSocketDisconnect

from gymvision_api import routes
from gymvision_api.contracts import CameraView
from gymvision_api.database import BackendSettings
from gymvision_api.main import create_app
from gymvision_api.schema_v1 import SCHEMAS, metadata
from gymvision_api.storage import StorageError, storage_path


@pytest.fixture
def client(tmp_path):
    settings = replace(BackendSettings.load(), password="", storage=tmp_path)
    with TestClient(create_app(settings), base_url="http://127.0.0.1:8765",
                    client=("127.0.0.1", 45000)) as http:
        yield http


def test_structured_database_failure_models_and_openapi(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/api/v1/health").json()["error"]["code"] == "database_unavailable"
    assert client.get("/api/v1/diagnostics").json()["database"] == "unavailable"
    assert len(client.get("/api/v1/models").json()) == 3
    schema = client.get("/openapi.json").json()
    assert "/api/v1/analyses/{job_id}/artifacts/{artifact_id}" in schema["paths"]
    assert schema["paths"]["/api/v1/videos"]["post"]["requestBody"]["required"]
    camera = CameraView.model_validate({"id": uuid4(), "created_at": datetime.now(timezone.utc),
                                        "organization_id": uuid4(), "label": "fixture",
                                        "kind": "virtual", "enabled": True})
    assert "organization_id" not in camera.model_dump()


def test_peer_guard_and_cors(client, monkeypatch):
    path = "/api/v1/models"
    for headers in ({"host": "outside.invalid"}, {"origin": "https://outside.invalid"},
                    {"sec-fetch-site": "cross-site"}):
        assert client.get(path, headers=headers).status_code == 403
    response = client.get(path, headers={"origin": "http://127.0.0.1:4271"})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:4271"
    with TestClient(client.app, base_url="http://127.0.0.1:8765",
                    client=("192.0.2.12", 45000)) as remote:
        assert remote.get(path).status_code == 403
    job_id, video_id, now = uuid4(), uuid4(), datetime.now(timezone.utc)
    monkeypatch.setattr(routes, "read_job", lambda settings, job: {
        "id": job, "video_id": video_id, "state": "completed", "cancel_requested": False,
        "created_at": now, "heartbeat_at": None, "finished_at": now})
    socket_url = f"ws://127.0.0.1:8765/ws/analyses/{job_id}"
    with client.websocket_connect(socket_url, headers={"origin": "http://127.0.0.1:4271"}) as socket:
        assert socket.receive_json()["id"] == str(job_id)
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(socket_url, headers={"origin": "https://outside.invalid"}):
            pass


def test_invalid_request_and_upload_rejected_before_database(client):
    invalid = client.post("/api/v1/athletes", json={"pseudonym": "fixture", "adult_test": False})
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "validation_failed"
    query = {"athlete_id": "00000000-0000-4000-8000-000000000001"}
    rejected = client.post("/api/v1/videos", params=query | {"filename": "../x.mp4"},
                           content=b"x", headers={"content-type": "application/octet-stream"})
    assert rejected.status_code == 422
    rejected = client.post("/api/v1/videos", params=query | {"filename": "x.mov"},
                           content=b"x", headers={"content-type": "application/octet-stream",
                                                   "content-length": "9999999999"})
    assert rejected.status_code == 413


def test_storage_containment(tmp_path):
    settings = replace(BackendSettings.load(), storage=tmp_path)
    assert storage_path(settings, "runs/id/overlay.mp4") == tmp_path / "runs/id/overlay.mp4"
    for key in ("../secret", "/absolute", "videos/../../secret", "videos/a\\b", "C:/secret", "a//b"):
        with pytest.raises(StorageError):
            storage_path(settings, key)


def test_postgres_ddl_compiles_with_scoped_relationships():
    assert set(table.schema for table in metadata.tables.values()) == set(SCHEMAS)
    ddl = str(CreateTable(metadata.tables["analysis.analysis_jobs"]).compile(dialect=postgresql.dialect()))
    assert "FOREIGN KEY(organization_id, video_id)" in ddl
    assert "WITH TIME ZONE" in ddl and "JSONB" in ddl
