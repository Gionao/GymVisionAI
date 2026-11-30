import asyncio
import json
import logging
import sys
from pathlib import Path

import httpx
import pytest

from gymvision_api.main import JsonFormatter, app
from gymvision_api.settings import API_PORT_KEY, WEB_PORT_KEY, get_project_port, read_port


def test_health() -> None:
    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get("/health")

    response = asyncio.run(request())
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("value", ["0", "65536", "invalid"])
def test_invalid_port(value: str) -> None:
    with pytest.raises(ValueError):
        read_port({"PORT": value}, "PORT", 8765)


def test_log_record_is_json() -> None:
    record = logging.LogRecord("gymvision", logging.INFO, "", 0, "started", (), None)
    payload = json.loads(JsonFormatter().format(record))
    assert payload["logger"] == "gymvision"
    assert payload["level"] == "INFO"
    assert payload["message"] == "started"


def test_project_ports_use_dotenv_and_process_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        'GYMVISION_API_PORT="8875" # API\nGYMVISION_WEB_PORT=4371 # Angular\n',
        encoding="utf-8",
    )
    monkeypatch.delenv(API_PORT_KEY, raising=False)
    monkeypatch.delenv(WEB_PORT_KEY, raising=False)
    assert get_project_port(API_PORT_KEY, env_file) == 8875
    assert get_project_port(WEB_PORT_KEY, env_file) == 4371
    monkeypatch.setenv(API_PORT_KEY, "9875")
    assert get_project_port(API_PORT_KEY, env_file) == 9875


def test_log_preserves_exception_traceback() -> None:
    try:
        raise RuntimeError("synthetic failure")
    except RuntimeError:
        record = logging.LogRecord(
            "gymvision", logging.ERROR, "", 0, "failed", (), sys.exc_info()
        )
    payload = json.loads(JsonFormatter().format(record))
    assert "Traceback" in payload["exception"]
    assert "RuntimeError: synthetic failure" in payload["exception"]



def test_access_log_uses_route_template_and_drops_query(caplog):
    from fastapi.testclient import TestClient

    with TestClient(app, base_url="http://127.0.0.1:8765", client=("127.0.0.1", 49152)) as client:
        with caplog.at_level(logging.INFO, logger="gymvision.access"):
            response = client.get("/api/v1/videos/not-a-uuid?filename=private-label.mov")
            assert response.status_code == 422
    messages = [record.getMessage() for record in caplog.records if record.name == "gymvision.access"]
    assert messages == ["GET /api/v1/videos/{video_id} 422"]
