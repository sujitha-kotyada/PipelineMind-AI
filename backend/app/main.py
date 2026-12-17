"""FastAPI application factory and entrypoint for PipelineMind AI."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.incidents import router as incidents_router
from app.api.memory_band import router as memory_band_router
from app.api.pipelines import router as pipelines_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import SessionLocal, check_database_connectivity, init_db
from app.memory.hindsight_adapter import HindsightMemoryAdapter
from app.simulator.engine import seed_default_pipelines

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize tables, seed synthetic pipelines, and log database connectivity."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info(
        "Starting %s (env=%s, db=%s)",
        settings.app_name,
        settings.app_env,
        settings.masked_database_url,
    )
    db_health = check_database_connectivity()
    if db_health.connected:
        init_db()
        with SessionLocal() as db:
            seed_default_pipelines(db)
            adapter = HindsightMemoryAdapter(settings)
            if adapter.is_configured:
                ok, err = await adapter.ensure_bank(db)
                if ok:
                    logger.info("Hindsight bank ready (bank=%s, url=%s)", settings.hindsight_bank_id, settings.hindsight_base_url)
                else:
                    logger.warning("Hindsight bank init warning: %s", err)
        logger.info(
            "Database ready (db=%s, version=%s)",
            db_health.database_name,
            db_health.server_version,
        )
    else:
        logger.warning("Database not reachable at startup: %s", db_health.error)
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level)

    application = FastAPI(
        title=settings.app_name,
        version="0.2.0",
        description="Self-learning ETL/ELT pipeline troubleshooting agent backend",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(health_router)
    application.include_router(pipelines_router)
    application.include_router(incidents_router)
    application.include_router(memory_band_router)

    @application.get("/", tags=["meta"])
    def root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "status": "running",
            "health": "/api/health",
        }

    return application


app = create_app()
