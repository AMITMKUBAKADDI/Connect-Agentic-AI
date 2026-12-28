"""SQLAlchemy 2.x async engine and session factory (Psycopg 3)."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings
from app.core.exceptions import ServiceUnavailableError

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    """Lazily construct the SQLAlchemy async engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        if not settings.is_db_configured:
            raise ServiceUnavailableError(
                "DATABASE_URL is not configured. Copy backend/.env.example to backend/.env and add your Supabase DB URL.",
                code="DB_NOT_CONFIGURED",
            )
        connect_args = {}
        # Supabase Transaction Pooler (port 6543) does not support server-side prepared statements
        if ":6543/" in settings.database_url:
            connect_args["prepare_threshold"] = None

        _engine = create_async_engine(
            settings.database_url,
            echo=settings.db_echo,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_pre_ping=True,
            connect_args=connect_args,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a scoped AsyncSession."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        yield session


async def dispose_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None
