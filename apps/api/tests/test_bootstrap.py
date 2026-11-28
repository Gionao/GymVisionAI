import asyncio
import json
import logging

import httpx
import pytest

from gymvision_api.main import JsonFormatter, app
from gymvision_api.settings import read_port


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
