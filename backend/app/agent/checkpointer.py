"""LangGraph PostgreSQL checkpointer backed by Supabase Session Pooler (port 5432).

Uses `AsyncCompatiblePostgresSaver` (wrapping sync `PostgresSaver` with `asyncio.to_thread`)
so `await graph.ainvoke(...)` works safely on BOTH Windows Python 3.14 (`ProactorEventLoop`,
where psycopg3 async mode fails) AND Linux (Render), without blocking FastAPI's event loop.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Sequence
from typing import Any

import structlog
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import Checkpoint, CheckpointMetadata, CheckpointTuple
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.core.config import Settings

logger = structlog.get_logger(__name__)

_pool: ConnectionPool | None = None
_saver: AsyncCompatiblePostgresSaver | None = None
_initialized: bool = False


class AsyncCompatiblePostgresSaver(PostgresSaver):
    """PostgresSaver that implements LangGraph's async interface via worker threads.

    Prevents `NotImplementedError` when FastAPI calls `await graph.ainvoke(...)`
    AND avoids `psycopg.InterfaceError` on Windows `ProactorEventLoop`.
    """

    async def aget_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        return await asyncio.to_thread(self.get_tuple, config)

    async def aput(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: dict[str, int | float | str],
    ) -> RunnableConfig:
        return await asyncio.to_thread(self.put, config, checkpoint, metadata, new_versions)

    async def aput_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        await asyncio.to_thread(self.put_writes, config, writes, task_id, task_path)

    async def alist(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> AsyncIterator[CheckpointTuple]:
        items = await asyncio.to_thread(
            lambda: list(self.list(config, filter=filter, before=before, limit=limit))
        )
        for item in items:
            yield item

    async def adelete_thread(self, thread_id: str) -> None:
        await asyncio.to_thread(self.delete_thread, thread_id)


def _to_libpq_conninfo(sqlalchemy_url: str) -> str:
    """Convert SQLAlchemy 'postgresql+psycopg://' URL to plain libpq 'postgresql://'."""
    return sqlalchemy_url.replace("postgresql+psycopg://", "postgresql://", 1)


def get_postgres_checkpointer(settings: Settings) -> AsyncCompatiblePostgresSaver | None:
    """Lazily initialize & setup LangGraph's async-compatible PostgresSaver.

    Returns None when DATABASE_URL is not configured (e.g. offline tests).
    """
    global _pool, _saver, _initialized

    if settings.langgraph_strict_msgpack:
        os.environ["LANGGRAPH_STRICT_MSGPACK"] = "true"

    raw_url = settings.database_migration_url or settings.database_url
    if not raw_url or "<project-ref>" in raw_url:
        return None

    # Use session/direct URL (avoid transaction pooler 6543 for prepared-statement checkpointer)
    if ":6543/" in raw_url:
        logger.warning(
            "langgraph_checkpointer_skipped_tx_pooler",
            reason="Use port 5432 Session Pooler for PostgresSaver.",
        )
        return None

    if _saver is None:
        conninfo = _to_libpq_conninfo(raw_url)
        _pool = ConnectionPool(
            conninfo=conninfo,
            min_size=1,
            max_size=4,
            open=True,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        )
        _saver = AsyncCompatiblePostgresSaver(_pool)

    if not _initialized:
        _saver.setup()
        _initialized = True
        logger.info("langgraph_postgres_checkpointer_ready")

    return _saver


def close_postgres_checkpointer() -> None:
    """Close the psycopg pool cleanly on app shutdown."""
    global _pool, _saver, _initialized
    if _pool is not None:
        _pool.close()
        _pool = None
    _saver = None
    _initialized = False
