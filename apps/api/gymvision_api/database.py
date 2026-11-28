"""Dedicated loopback database and local service settings."""
from dataclasses import dataclass, field
from functools import cached_property
import os
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import URL, create_engine

from .settings import API_PORT_KEY, DEFAULT_PORTS, ENV_FILE, WEB_PORT_KEY, read_port

ROOT = ENV_FILE.parent


@dataclass(frozen=True)
class BackendSettings:
    password: str = field(repr=False)
    db_port: int
    storage: Path
    max_upload_bytes: int
    ffprobe: str
    pose_python: Path
    origins: frozenset[str]

    @classmethod
    def load(cls):
        env = {key: value for key, value in dotenv_values(ENV_FILE).items() if value is not None}
        env.update(os.environ)
        db_port = read_port(env, "GYMVISION_DB_PORT", 55432)
        ports = (read_port(env, key, DEFAULT_PORTS[key]) for key in (API_PORT_KEY, WEB_PORT_KEY))
        origins = frozenset(f"http://{host}:{port}" for port in ports
                            for host in ("localhost", "127.0.0.1", "[::1]"))
        limit = int(env.get("GYMVISION_MAX_UPLOAD_BYTES", 512 * 1024**2))
        if not 0 < limit <= 8 * 1024**3:
            raise ValueError("Invalid GYMVISION_MAX_UPLOAD_BYTES")
        default_interpreter = ROOT / ".runtime/tracking" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        return cls(env.get("GYMVISION_DB_PASSWORD", ""), db_port,
                   Path(env.get("GYMVISION_STORAGE", ROOT / "storage")).resolve(), limit,
                   env.get("GYMVISION_FFPROBE", "ffprobe"),
                   Path(os.path.abspath(env.get("GYMVISION_POSE_PYTHON", default_interpreter))), origins)

    @cached_property
    def engine(self):
        return database_engine(self)


def database_engine(settings=None):
    settings = settings if settings is not None else BackendSettings.load()
    if not settings.password:
        raise DatabaseConfigurationError("GymVision database password is missing")
    url = URL.create("postgresql+psycopg", username="gymvision", password=settings.password,
                     host="127.0.0.1", port=settings.db_port, database="gymvision")
    return create_engine(url, pool_pre_ping=True, hide_parameters=True,
                         connect_args={"connect_timeout": 3, "options": "-c timezone=UTC -c statement_timeout=15000"})


class DatabaseConfigurationError(RuntimeError):
    pass
