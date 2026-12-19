"""add canonical dependency identity, restrictive deletes, and scan-scoped provider constraints

Revision ID: 0002_dep_identity_history
Revises: 0001_initial_schema
Create Date: 2026-12-19

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from packaging.utils import canonicalize_name, canonicalize_version
from packaging.version import InvalidVersion, Version

revision: str = "0002_dep_identity_history"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _preflight_and_backfill_dependencies(conn: sa.Connection) -> None:
    """Backfill normalized_package_name & canonical_version safely; fail on conflicts."""
    rows = conn.execute(
        sa.text(
            "SELECT id, team_id, ecosystem, package_name, installed_version FROM dependencies"
        )
    ).mappings().all()

    seen: set[tuple[str, str, str, str]] = set()
    for row in rows:
        norm_name = canonicalize_name(row["package_name"].strip())
        try:
            canon_ver = canonicalize_version(Version(row["installed_version"].strip()))
        except InvalidVersion as exc:
            raise RuntimeError(
                f"Cannot migrate dependency {row['id']}: invalid PEP 440 version "
                f"'{row['installed_version']}'."
            ) from exc

        key = (str(row["team_id"]), row["ecosystem"], norm_name, canon_ver)
        if key in seen:
            raise RuntimeError(
                f"Canonical dependency duplicate detected during migration for team "
                f"{row['team_id']}: ({row['ecosystem']}, {norm_name}, {canon_ver}). "
                "Resolve conflicts manually before applying migration 0002."
            )
        seen.add(key)

        conn.execute(
            sa.text(
                """
                UPDATE dependencies
                SET normalized_package_name = :norm_name,
                    canonical_version = :canon_ver
                WHERE id = :dep_id
                """
            ),
            {"norm_name": norm_name, "canon_ver": canon_ver, "dep_id": row["id"]},
        )


def _preflight_provider_scan_run_ids(conn: sa.Connection) -> None:
    """Abort without deleting data if any provider row lacks scan_run_id."""
    for table in ("raw_api_responses", "package_metadata", "vulnerabilities", "repository_health"):
        null_count = conn.execute(
            sa.text(f"SELECT count(*) FROM {table} WHERE scan_run_id IS NULL")
        ).scalar_one()
        if null_count > 0:
            raise RuntimeError(
                f"Cannot migrate {table}: found {null_count} row(s) with NULL scan_run_id. "
                "Reconcile orphaned records manually before applying migration 0002."
            )


def upgrade() -> None:
    conn = op.get_bind()
    is_offline = op.get_context().as_sql

    # 1. Dependency canonical identity columns (safe backfill when online)
    op.add_column(
        "dependencies",
        sa.Column("normalized_package_name", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "dependencies",
        sa.Column("canonical_version", sa.String(length=128), nullable=True),
    )

    if not is_offline:
        _preflight_and_backfill_dependencies(conn)
        _preflight_provider_scan_run_ids(conn)

    op.alter_column("dependencies", "normalized_package_name", nullable=False)
    op.alter_column("dependencies", "canonical_version", nullable=False)
    op.create_index(
        op.f("ix_dependencies_normalized_package_name"),
        "dependencies",
        ["normalized_package_name"],
        unique=False,
    )
    op.create_check_constraint(
        op.f("ck_dependencies_normalized_package_name_not_blank"),
        "dependencies",
        "length(btrim(normalized_package_name)) > 0",
    )
    op.create_check_constraint(
        op.f("ck_dependencies_canonical_version_not_blank"),
        "dependencies",
        "length(btrim(canonical_version)) > 0",
    )

    # Replace old raw-value unique constraint with canonical identity unique constraint
    op.drop_constraint(
        op.f("uq_dependencies_team_id_ecosystem_package_name_installed_version"),
        "dependencies",
        type_="unique",
    )
    op.create_unique_constraint(
        "uq_dependencies_team_canonical_identity",
        "dependencies",
        ["team_id", "ecosystem", "normalized_package_name", "canonical_version"],
    )

    # 2. Historical data protection: switch FKs from CASCADE -> RESTRICT
    op.drop_constraint(
        op.f("fk_teams_organization_id_organizations"),
        "teams",
        type_="foreignkey",
    )
    op.create_foreign_key(
        op.f("fk_teams_organization_id_organizations"),
        "teams",
        "organizations",
        ["organization_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.drop_constraint(
        "fk_dependencies_org_team_teams",
        "dependencies",
        type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_dependencies_org_team_teams",
        "dependencies",
        "teams",
        ["organization_id", "team_id"],
        ["organization_id", "id"],
        ondelete="RESTRICT",
    )

    op.drop_constraint(
        op.f("fk_scan_runs_dependency_id_dependencies"),
        "scan_runs",
        type_="foreignkey",
    )
    op.create_foreign_key(
        op.f("fk_scan_runs_dependency_id_dependencies"),
        "scan_runs",
        "dependencies",
        ["dependency_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    # 3. scan_runs timestamp ordering & composite lookup index
    op.create_check_constraint(
        op.f("ck_scan_runs_completed_after_started"),
        "scan_runs",
        "completed_at IS NULL OR completed_at >= started_at",
    )
    op.create_index(
        "ix_scan_runs_dependency_started_at",
        "scan_runs",
        ["dependency_id", sa.text("started_at DESC")],
        unique=False,
    )

    # 4. Provider tables: remove redundant dependency_id, make scan_run_id NOT NULL + RESTRICT,
    #    and enforce per-scan uniqueness & validation constraints.
    # raw_api_responses
    op.drop_constraint(
        op.f("fk_raw_api_responses_dependency_id_dependencies"),
        "raw_api_responses",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_raw_api_responses_dependency_id"), table_name="raw_api_responses")
    op.drop_column("raw_api_responses", "dependency_id")
    op.drop_constraint(
        op.f("fk_raw_api_responses_scan_run_id_scan_runs"),
        "raw_api_responses",
        type_="foreignkey",
    )
    op.alter_column("raw_api_responses", "scan_run_id", nullable=False)
    op.create_foreign_key(
        op.f("fk_raw_api_responses_scan_run_id_scan_runs"),
        "raw_api_responses",
        "scan_runs",
        ["scan_run_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        op.f("ck_raw_api_responses_valid_http_status_code"),
        "raw_api_responses",
        "status_code IS NULL OR (status_code >= 100 AND status_code <= 599)",
    )
    op.create_index(
        "ix_raw_api_responses_scan_run_provider",
        "raw_api_responses",
        ["scan_run_id", "provider"],
        unique=False,
    )

    # package_metadata
    op.drop_constraint(
        op.f("fk_package_metadata_dependency_id_dependencies"),
        "package_metadata",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_package_metadata_dependency_id"), table_name="package_metadata")
    op.drop_column("package_metadata", "dependency_id")
    op.drop_constraint(
        op.f("fk_package_metadata_scan_run_id_scan_runs"),
        "package_metadata",
        type_="foreignkey",
    )
    op.alter_column("package_metadata", "scan_run_id", nullable=False)
    op.create_foreign_key(
        op.f("fk_package_metadata_scan_run_id_scan_runs"),
        "package_metadata",
        "scan_runs",
        ["scan_run_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_package_metadata_scan_run_id",
        "package_metadata",
        ["scan_run_id"],
    )

    # vulnerabilities
    op.drop_constraint(
        op.f("fk_vulnerabilities_dependency_id_dependencies"),
        "vulnerabilities",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_vulnerabilities_dependency_id"), table_name="vulnerabilities")
    op.drop_column("vulnerabilities", "dependency_id")
    op.drop_constraint(
        op.f("fk_vulnerabilities_scan_run_id_scan_runs"),
        "vulnerabilities",
        type_="foreignkey",
    )
    op.alter_column("vulnerabilities", "scan_run_id", nullable=False)
    op.create_foreign_key(
        op.f("fk_vulnerabilities_scan_run_id_scan_runs"),
        "vulnerabilities",
        "scan_runs",
        ["scan_run_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_vulnerabilities_scan_advisory",
        "vulnerabilities",
        ["scan_run_id", "advisory_id"],
    )
    op.create_check_constraint(
        op.f("ck_vulnerabilities_advisory_id_not_blank"),
        "vulnerabilities",
        "length(btrim(advisory_id)) > 0",
    )

    # repository_health
    op.drop_constraint(
        op.f("fk_repository_health_dependency_id_dependencies"),
        "repository_health",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_repository_health_dependency_id"), table_name="repository_health")
    op.drop_column("repository_health", "dependency_id")
    op.drop_constraint(
        op.f("fk_repository_health_scan_run_id_scan_runs"),
        "repository_health",
        type_="foreignkey",
    )
    op.alter_column("repository_health", "scan_run_id", nullable=False)
    op.create_foreign_key(
        op.f("fk_repository_health_scan_run_id_scan_runs"),
        "repository_health",
        "scan_runs",
        ["scan_run_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(
        "uq_repository_health_scan_run_id",
        "repository_health",
        ["scan_run_id"],
    )
    op.create_check_constraint(
        op.f("ck_repository_health_repository_url_not_blank"),
        "repository_health",
        "length(btrim(repository_url)) > 0",
    )


def downgrade() -> None:
    conn = op.get_bind()
    is_offline = op.get_context().as_sql

    # Restore provider tables' dependency_id (backfill from scan_runs when online)
    for table in ("repository_health", "vulnerabilities", "package_metadata", "raw_api_responses"):
        op.add_column(
            table,
            sa.Column("dependency_id", sa.UUID(), nullable=True),
        )
        if not is_offline:
            conn.execute(
                sa.text(
                    f"""
                    UPDATE {table} AS p
                    SET dependency_id = s.dependency_id
                    FROM scan_runs AS s
                    WHERE p.scan_run_id = s.id
                    """
                )
            )
        op.alter_column(table, "dependency_id", nullable=False)
        op.create_index(op.f(f"ix_{table}_dependency_id"), table, ["dependency_id"], unique=False)
        op.create_foreign_key(
            op.f(f"fk_{table}_dependency_id_dependencies"),
            table,
            "dependencies",
            ["dependency_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.drop_constraint(op.f(f"fk_{table}_scan_run_id_scan_runs"), table, type_="foreignkey")
        op.alter_column(table, "scan_run_id", nullable=True)
        op.create_foreign_key(
            op.f(f"fk_{table}_scan_run_id_scan_runs"),
            table,
            "scan_runs",
            ["scan_run_id"],
            ["id"],
            ondelete="SET NULL",
        )

    op.drop_constraint(
        op.f("ck_repository_health_repository_url_not_blank"),
        "repository_health",
        type_="check",
    )
    op.drop_constraint("uq_repository_health_scan_run_id", "repository_health", type_="unique")

    op.drop_constraint(
        op.f("ck_vulnerabilities_advisory_id_not_blank"),
        "vulnerabilities",
        type_="check",
    )
    op.drop_constraint("uq_vulnerabilities_scan_advisory", "vulnerabilities", type_="unique")

    op.drop_constraint("uq_package_metadata_scan_run_id", "package_metadata", type_="unique")

    op.drop_index("ix_raw_api_responses_scan_run_provider", table_name="raw_api_responses")
    op.drop_constraint(
        op.f("ck_raw_api_responses_valid_http_status_code"),
        "raw_api_responses",
        type_="check",
    )

    op.drop_index("ix_scan_runs_dependency_started_at", table_name="scan_runs")
    op.drop_constraint(op.f("ck_scan_runs_completed_after_started"), "scan_runs", type_="check")

    op.drop_constraint(op.f("fk_scan_runs_dependency_id_dependencies"), "scan_runs", type_="foreignkey")
    op.create_foreign_key(
        op.f("fk_scan_runs_dependency_id_dependencies"),
        "scan_runs",
        "dependencies",
        ["dependency_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.drop_constraint("fk_dependencies_org_team_teams", "dependencies", type_="foreignkey")
    op.create_foreign_key(
        "fk_dependencies_org_team_teams",
        "dependencies",
        "teams",
        ["organization_id", "team_id"],
        ["organization_id", "id"],
        ondelete="CASCADE",
    )

    op.drop_constraint(op.f("fk_teams_organization_id_organizations"), "teams", type_="foreignkey")
    op.create_foreign_key(
        op.f("fk_teams_organization_id_organizations"),
        "teams",
        "organizations",
        ["organization_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.drop_constraint("uq_dependencies_team_canonical_identity", "dependencies", type_="unique")
    op.create_unique_constraint(
        op.f("uq_dependencies_team_id_ecosystem_package_name_installed_version"),
        "dependencies",
        ["team_id", "ecosystem", "package_name", "installed_version"],
    )
    op.drop_constraint(
        op.f("ck_dependencies_canonical_version_not_blank"),
        "dependencies",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_dependencies_normalized_package_name_not_blank"),
        "dependencies",
        type_="check",
    )
    op.drop_index(op.f("ix_dependencies_normalized_package_name"), table_name="dependencies")
    op.drop_column("dependencies", "canonical_version")
    op.drop_column("dependencies", "normalized_package_name")
