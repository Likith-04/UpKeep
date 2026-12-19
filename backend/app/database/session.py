from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

ALLOWED_LOCAL_TEST_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
EXPECTED_LOCAL_TEST_PORT = 5432
EXPECTED_LOCAL_TEST_DB = "upkeep_test"
EXPECTED_LOCAL_TEST_USER = "upkeep_test_user"


def create_db_engine(
    database_url: str,
    *,
    pool_size: int | None = None,
    max_overflow: int | None = None,
    pool_timeout: int | None = None,
    connect_timeout: int | None = None,
) -> Engine:
    """Create a portable PostgreSQL SQLAlchemy 2.x engine with explicit pooling & timeouts."""
    if not database_url:
        raise ValueError("Database URL must be configured before creating an engine.")

    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=pool_size if pool_size is not None else settings.DB_POOL_SIZE,
        max_overflow=max_overflow if max_overflow is not None else settings.DB_MAX_OVERFLOW,
        pool_timeout=(
            pool_timeout if pool_timeout is not None else settings.DB_POOL_TIMEOUT_SECONDS
        ),
        connect_args={
            "connect_timeout": (
                connect_timeout
                if connect_timeout is not None
                else settings.DB_CONNECT_TIMEOUT_SECONDS
            )
        },
        future=True,
    )


def _canonical_host(host: str | None) -> str:
    normalized = (host or "").strip().lower()
    if normalized in {"localhost", "127.0.0.1", "::1"}:
        return "local"
    return normalized


def assert_safe_test_database_url(
    test_database_url: str,
    dev_database_url: str | None = None,
) -> None:
    """Strictly verify TEST_DATABASE_URL points to the isolated local upkeep_test target.

    Refuses ambiguous, non-local, wrong-port, wrong-db, wrong-role, or dev-matching URLs.
    Never includes credentials in exception messages.
    """
    if not test_database_url or not test_database_url.strip():
        raise ValueError("TEST_DATABASE_URL must be configured for integration tests.")

    test_url = make_url(test_database_url)
    test_host = (test_url.host or "").strip().lower()
    test_port = test_url.port if test_url.port is not None else 5432
    test_db_name = (test_url.database or "").strip()
    test_user = (test_url.username or "").strip()

    if test_host not in ALLOWED_LOCAL_TEST_HOSTS:
        raise RuntimeError(
            f"Refusing to run destructive tests against unexpected host '{test_host or '<empty>'}'."
        )

    if test_port != EXPECTED_LOCAL_TEST_PORT:
        raise RuntimeError(
            f"Refusing to run destructive tests against unexpected port {test_port}."
        )

    if test_db_name != EXPECTED_LOCAL_TEST_DB:
        raise RuntimeError(
            f"Refusing to run destructive tests against database '{test_db_name or '<empty>'}'; "
            f"expected exact name '{EXPECTED_LOCAL_TEST_DB}'."
        )

    if test_user != EXPECTED_LOCAL_TEST_USER:
        raise RuntimeError(
            f"Refusing to run destructive tests as role '{test_user or '<empty>'}'; "
            f"expected exact role '{EXPECTED_LOCAL_TEST_USER}'."
        )

    if dev_database_url and dev_database_url.strip():
        dev_url = make_url(dev_database_url)
        dev_port = dev_url.port if dev_url.port is not None else 5432
        dev_db_name = (dev_url.database or "").strip()
        if (
            _canonical_host(test_url.host) == _canonical_host(dev_url.host)
            and test_port == dev_port
            and test_db_name == dev_db_name
        ):
            raise RuntimeError(
                "Refusing to run destructive tests: TEST_DATABASE_URL targets the same database as DATABASE_URL."
            )


def verify_connected_test_database(connection: Connection) -> None:
    """Verify the actual connected PostgreSQL database and role before destructive operations."""
    actual_db, actual_user = connection.execute(
        text("SELECT current_database(), current_user")
    ).one()

    if actual_db != EXPECTED_LOCAL_TEST_DB:
        raise RuntimeError(
            f"Connected database mismatch: got '{actual_db}', expected '{EXPECTED_LOCAL_TEST_DB}'."
        )

    if actual_user != EXPECTED_LOCAL_TEST_USER:
        raise RuntimeError(
            f"Connected role mismatch: got '{actual_user}', expected '{EXPECTED_LOCAL_TEST_USER}'."
        )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Lazily create and cache the application database engine."""
    if not settings.DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured.")
    return create_db_engine(settings.DATABASE_URL)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Lazily create and cache the application session factory."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    session_factory = get_session_factory()
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


def check_database_readiness(engine: Engine | None = None) -> bool:
    """Run a lightweight SELECT 1 probe with bounded timeouts; never raise or leak details."""
    try:
        target_engine = engine if engine is not None else get_engine()
        with target_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
