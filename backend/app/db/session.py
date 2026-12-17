"""SQLAlchemy engine, declarative base, and modular SQLite/PostgreSQL connectivity."""

from collections.abc import Generator
from dataclasses import dataclass
import logging

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings
from app.core.logging import redact_secrets

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


@dataclass(frozen=True)
class DatabaseHealthResult:
    """Result of a live database connectivity check."""

    connected: bool
    database_name: str | None = None
    database_user: str | None = None
    server_version: str | None = None
    error: str | None = None


def build_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine supporting both SQLite and PostgreSQL."""
    url = database_url or get_settings().database_url
    is_sqlite = url.startswith("sqlite")
    connect_args = {"check_same_thread": False} if is_sqlite else {}
    db_engine = create_engine(url, pool_pre_ping=True, future=True, connect_args=connect_args)

    if is_sqlite:
        @event.listens_for(db_engine, "connect")
        def _enable_sqlite_fks(dbapi_conn, _conn_record) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return db_engine


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db(target_engine: Engine | None = None) -> None:
    """Create database tables if they do not exist yet."""
    import app.db.models  # noqa: F401  Ensure all ORM models are registered

    Base.metadata.create_all(bind=target_engine or engine)


def get_db() -> Generator[Session, None, None]:
    """Yield a transactional SQLAlchemy session for FastAPI endpoints."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_connectivity(target_engine: Engine | None = None) -> DatabaseHealthResult:
    """Execute a live query against the configured database and report sanitized status."""
    db_engine = target_engine or engine
    try:
        with db_engine.connect() as conn:
            if db_engine.dialect.name == "sqlite":
                ver = conn.execute(text("SELECT sqlite_version()")).scalar_one()
                return DatabaseHealthResult(
                    connected=True,
                    database_name=str(db_engine.url.database or "sqlite"),
                    database_user="local",
                    server_version=f"SQLite {ver}",
                )
            row = conn.execute(
                text("SELECT current_database(), current_user, version()")
            ).one()
            return DatabaseHealthResult(
                connected=True,
                database_name=str(row[0]),
                database_user=str(row[1]),
                server_version=str(row[2]).split(",")[0],
            )
    except SQLAlchemyError as exc:
        sanitized = redact_secrets(str(exc.__cause__ or exc))
        logger.warning("Database health check failed: %s", sanitized)
        return DatabaseHealthResult(
            connected=False,
            error=sanitized,
        )
