from collections.abc import Mapping


def read_port(env: Mapping[str, str], key: str, default: int) -> int:
    port = int(env.get(key, str(default)))
    if not 1 <= port <= 65535:
        raise ValueError(f"{key} must be between 1 and 65535")
    return port
