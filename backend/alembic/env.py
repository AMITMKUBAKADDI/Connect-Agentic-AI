"""Alembic migration environment configured for Supabase PostgreSQL + LangGraph."""

from __future__ import annotations

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.core.config import get_settings
from app.db import models  # noqa: F401 — ensure all Phase 1 models are registered
from app.db.base import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Tables managed outside Alembic (LangGraph Postgres checkpointer + Supabase internals)
IGNORED_TABLES = {
    "checkpoints",
    "checkpoint_blobs",
    "checkpoint_writes",
    "checkpoint_migrations",
}
IGNORED_SCHEMAS = {"auth", "storage", "extensions", "realtime", "graphql", "graphql_public", "vault"}


def get_migration_url() -> str:
    settings = get_settings()
    url = settings.database_migration_url or settings.database_url
    if not url or "<project-ref>" in url:
        raise RuntimeError(
            "DATABASE_MIGRATION_URL (or DATABASE_URL) is not configured. "
            "Set your Supabase direct/session pooler URL in backend/.env."
        )
    return url


def include_object(object_, name, type_, reflected, compare_to):
    if type_ == "table":
        if object_.schema in IGNORED_SCHEMAS:
            return False
        if name in IGNORED_TABLES:
            return False
    return True


def run_migrations_offline() -> None:
    context.configure(
        url=get_migration_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_object=include_object,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_migration_url()
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_object=include_object,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
