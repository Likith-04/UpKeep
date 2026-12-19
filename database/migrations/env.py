from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

import app.models  # noqa: F401 - register all ORM models on Base.metadata
from app.core.config import settings
from app.database.base import Base
from app.database.session import assert_safe_test_database_url, verify_connected_test_database

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def resolve_database_url() -> str:
    """Resolve migration URL dynamically without hardcoding credentials in alembic.ini."""
    x_args = context.get_x_argument(as_dictionary=True)
    target = x_args.get("target", "default")

    if target == "test":
        if not settings.TEST_DATABASE_URL:
            raise RuntimeError("TEST_DATABASE_URL must be configured for '-x target=test'.")
        assert_safe_test_database_url(
            settings.TEST_DATABASE_URL,
            dev_database_url=settings.DATABASE_URL,
        )
        return settings.TEST_DATABASE_URL

    if not settings.DATABASE_URL:
        raise RuntimeError("DATABASE_URL must be configured to run Alembic migrations.")
    return settings.DATABASE_URL


def run_migrations_offline() -> None:
    url = resolve_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = resolve_database_url()
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = url

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args={"connect_timeout": settings.DB_CONNECT_TIMEOUT_SECONDS},
    )

    x_args = context.get_x_argument(as_dictionary=True)
    if x_args.get("target", "default") == "test":
        # Verify on a separate read-only connection so SQLAlchemy 2.x autobegin
        # never wraps Alembic's migration transaction.
        with connectable.connect() as check_connection:
            verify_connected_test_database(check_connection)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
