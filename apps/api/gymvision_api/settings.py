import os
import sys
from collections.abc import Mapping
from pathlib import Path

from dotenv import dotenv_values


ENV_FILE = Path(__file__).resolve().parents[3] / ".env"
API_PORT_KEY = "GYMVISION_API_PORT"
WEB_PORT_KEY = "GYMVISION_WEB_PORT"
DEFAULT_PORTS = {API_PORT_KEY: 8765, WEB_PORT_KEY: 4271}


def read_port(env: Mapping[str, str], key: str, default: int) -> int:
    port = int(env.get(key, str(default)))
    if not 1 <= port <= 65535:
        raise ValueError(f"{key} must be between 1 and 65535")
    return port


def get_project_port(key: str, env_file: Path = ENV_FILE) -> int:
    file_values = dotenv_values(env_file)
    env = {name: value for name, value in file_values.items() if value is not None}
    env.update(os.environ)
    return read_port(env, key, DEFAULT_PORTS[key])


if __name__ == "__main__":
    print(get_project_port(sys.argv[1]))
