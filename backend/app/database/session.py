"""SQLAlchemy engine and session management for Supabase PostgreSQL."""

from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool, QueuePool

from app.core.config import Settings, get_settings

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def build_engine(settings: Settings | None = None) -> Engine:
    """Create a SQLAlchemy engine configured for Supabase / Vercel."""
    cfg = settings or get_settings()
    database_url = cfg.effective_database_url()

    use_serverless_pool = cfg.is_vercel or cfg.db_pool_mode == "serverless"
    # Disable psycopg server-side prepared statements for PgBouncer transaction mode.
    connect_args = {"prepare_threshold": None, "connect_timeout": cfg.db_pool_timeout}

    if use_serverless_pool:
        return create_engine(
            database_url,
            poolclass=NullPool,
            pool_pre_ping=True,
            connect_args=connect_args,
        )

    return create_engine(
        database_url,
        poolclass=QueuePool,
        pool_size=cfg.db_pool_size,
        max_overflow=cfg.db_max_overflow,
        pool_timeout=cfg.db_pool_timeout,
        pool_pre_ping=True,
        connect_args=connect_args,
    )


def get_engine() -> Engine:
    """Return lazily initialized singleton SQLAlchemy engine."""
    global _engine
    if _engine is None:
        _engine = build_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return lazily initialized sessionmaker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _session_factory


def reset_db_engine() -> None:
    """Dispose cached engine/sessionmaker (used in tests or config reloads)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
    get_settings.cache_clear()


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session."""
    factory = get_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()


def check_database_connectivity(settings: Settings | None = None) -> tuple[bool, str]:
    """Run a lightweight SELECT 1 probe against PostgreSQL."""
    cfg = settings or get_settings()
    engine = get_engine() if settings is None else build_engine(cfg)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, "Database connection healthy."
    finally:
        if settings is not None:
            engine.dispose()
