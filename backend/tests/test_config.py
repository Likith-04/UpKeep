from unittest.mock import MagicMock

import pytest

from app.core.config import Settings
from app.database.session import (
    assert_safe_test_database_url,
    verify_connected_test_database,
)


def test_settings_hide_database_urls_in_repr() -> None:
    cfg = Settings(
        _env_file=None,
        DATABASE_URL="postgresql+psycopg://upkeep_dev_user:super-secret@localhost:5432/upkeep_dev",
        TEST_DATABASE_URL="postgresql+psycopg://upkeep_test_user:other-secret@localhost:5432/upkeep_test",
    )
    rendered = repr(cfg)
    assert "super-secret" not in rendered
    assert "other-secret" not in rendered
    assert "DATABASE_URL" not in rendered
    assert "TEST_DATABASE_URL" not in rendered


def test_safe_test_database_guard_accepts_exact_local_upkeep_test() -> None:
    assert_safe_test_database_url(
        "postgresql+psycopg://upkeep_test_user:p@localhost:5432/upkeep_test",
        dev_database_url="postgresql+psycopg://upkeep_dev_user:p@localhost:5432/upkeep_dev",
    )


def test_safe_test_database_guard_rejects_empty_url() -> None:
    with pytest.raises(ValueError, match="must be configured"):
        assert_safe_test_database_url("")


def test_safe_test_database_guard_rejects_dev_db_name() -> None:
    with pytest.raises(RuntimeError, match="expected exact name 'upkeep_test'"):
        assert_safe_test_database_url(
            "postgresql+psycopg://upkeep_test_user:p@localhost:5432/upkeep_dev",
        )


def test_safe_test_database_guard_rejects_unexpected_test_suffix_db() -> None:
    with pytest.raises(RuntimeError, match="expected exact name 'upkeep_test'"):
        assert_safe_test_database_url(
            "postgresql+psycopg://upkeep_test_user:p@localhost:5432/other_test",
        )


def test_safe_test_database_guard_rejects_unexpected_host() -> None:
    with pytest.raises(RuntimeError, match="unexpected host"):
        assert_safe_test_database_url(
            "postgresql+psycopg://upkeep_test_user:p@db.example.com:5432/upkeep_test",
        )


def test_safe_test_database_guard_rejects_unexpected_port() -> None:
    with pytest.raises(RuntimeError, match="unexpected port"):
        assert_safe_test_database_url(
            "postgresql+psycopg://upkeep_test_user:p@localhost:5433/upkeep_test",
        )


def test_safe_test_database_guard_rejects_unexpected_role() -> None:
    with pytest.raises(RuntimeError, match="expected exact role 'upkeep_test_user'"):
        assert_safe_test_database_url(
            "postgresql+psycopg://postgres:p@localhost:5432/upkeep_test",
        )


def test_safe_test_database_guard_rejects_matching_dev_and_test_target() -> None:
    with pytest.raises(RuntimeError, match="same database as DATABASE_URL"):
        assert_safe_test_database_url(
            "postgresql+psycopg://upkeep_test_user:p@127.0.0.1:5432/upkeep_test",
            dev_database_url="postgresql+psycopg://upkeep_dev_user:p@localhost:5432/upkeep_test",
        )


def test_verify_connected_test_database_rejects_mismatched_identity() -> None:
    fake_conn = MagicMock()
    fake_conn.execute.return_value.one.return_value = ("upkeep_dev", "upkeep_test_user")
    with pytest.raises(RuntimeError, match="Connected database mismatch"):
        verify_connected_test_database(fake_conn)

    fake_conn.execute.return_value.one.return_value = ("upkeep_test", "postgres")
    with pytest.raises(RuntimeError, match="Connected role mismatch"):
        verify_connected_test_database(fake_conn)
