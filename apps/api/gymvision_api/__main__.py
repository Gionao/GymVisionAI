import os
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

from .main import LOG_CONFIG, app
from .settings import read_port

load_dotenv(Path(__file__).resolve().parents[3] / ".env")


def main() -> None:
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=read_port(os.environ, "GYMVISION_API_PORT", 8765),
        log_config=LOG_CONFIG,
    )


if __name__ == "__main__":
    main()
