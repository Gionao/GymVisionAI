import json
import logging
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from .dataset import router as dataset_router
from .database import BackendSettings, DatabaseConfigurationError
from .experiments import router as experiments_router
from .repository import Problem
from .replay import router as replay_router
from .routes import peer_allowed, router, socket_router


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload)


LOG_CONFIG = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": JsonFormatter}},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
        }
    },
    "root": {"handlers": ["console"], "level": "INFO"},
}

def error_response(status, code, message, **extra):
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message, **extra}})


def create_app(settings: BackendSettings | None = None):
    app = FastAPI(title="GymVision AI", version="0.1.0")
    app.state.backend = settings if settings is not None else BackendSettings.load()

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.middleware("http")
    async def protect_local_resources(request: Request, call_next):
        if request.url.path.startswith(("/api/v1", "/ws/")) and not peer_allowed(request, app.state.backend):
            return error_response(403, "local_access_only", "Accesso consentito soltanto da origini locali")
        response = await call_next(request)
        route = request.scope.get("route")
        logging.getLogger("gymvision.access").info(
            "%s %s %s", request.method, getattr(route, "path", "<unmatched>"), response.status_code,
        )
        if request.url.path.startswith("/api/v1/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(Problem)
    async def problem_handler(request, error):
        return error_response(error.status, error.code, error.message)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request, error):
        facts = [{"location": list(item["loc"]), "type": item["type"]} for item in error.errors()]
        return error_response(422, "validation_failed", "Richiesta non valida", fields=facts)

    @app.exception_handler(IntegrityError)
    async def conflict_handler(request, error):
        return error_response(409, "constraint_conflict", "La risorsa è in conflitto con i dati esistenti")

    @app.exception_handler(SQLAlchemyError)
    @app.exception_handler(DatabaseConfigurationError)
    async def database_handler(request, error):
        return error_response(503, "database_unavailable", "Database GymVision non disponibile")

    @app.exception_handler(OSError)
    async def storage_handler(request, error):
        return error_response(503, "storage_unavailable", "Filesystem GymVision non disponibile")

    app.add_middleware(CORSMiddleware, allow_origins=sorted(app.state.backend.origins),
                       allow_methods=["GET", "POST", "PUT", "DELETE"],
                       allow_headers=["Content-Type", "Idempotency-Key", "Range"],
                       expose_headers=["Location", "Content-Range"])
    app.include_router(router)
    app.include_router(replay_router)
    app.include_router(dataset_router)
    app.include_router(experiments_router)
    app.include_router(socket_router)
    return app


app = create_app()
