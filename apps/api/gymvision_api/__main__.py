import argparse

import uvicorn

from .main import LOG_CONFIG, app
from .settings import API_PORT_KEY, get_project_port


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int)
    options = parser.parse_args()
    port = options.port if options.port is not None else get_project_port(API_PORT_KEY)
    if not 1 <= port <= 65535:
        parser.error("--port must be between 1 and 65535")

    uvicorn.run(
        app,
        host="127.0.0.1",
        proxy_headers=False,
        access_log=False,
        port=port,
        log_config=LOG_CONFIG,
    )


if __name__ == "__main__":
    main()
