"""Entorno de Alembic: toma la conexión de la configuración de la aplicación."""

import asyncio
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

import rinde.accounts.infrastructure.tables
import rinde.alerts.infrastructure.tables
import rinde.auth.infrastructure.tables
import rinde.budgets.infrastructure.tables
import rinde.imports.infrastructure.tables
import rinde.inflation.infrastructure.tables
import rinde.preferences.infrastructure.tables
import rinde.rates.infrastructure.tables
import rinde.transactions.infrastructure.tables  # noqa: F401  (registra las tablas en el MetaData)
from rinde.config import MigrationSettings
from rinde.shared.infrastructure.database import metadata

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Todas las tablas se registran en este MetaData: `alembic check` compara el modelo con la base.
target_metadata = metadata

# Las migraciones corren con el rol dueño del esquema, no con el de la API (ADR-0037).
_URL = MigrationSettings().migrations_database_url.get_secret_value()


def run_migrations_offline() -> None:
    context.configure(
        url=_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def _run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_async_engine(
        _URL,
        poolclass=pool.NullPool,
    )
    async with engine.connect() as connection:
        await connection.run_sync(_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    # psycopg asíncrono no funciona con el loop por defecto de Windows.
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    asyncio.run(run_migrations_online(), loop_factory=loop_factory)
