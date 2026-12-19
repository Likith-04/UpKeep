"""create initial 8-table schema with organizations and teams

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-19

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. organizations
    op.create_table(
        "organizations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=128), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(btrim(name)) > 0",
            name=op.f("ck_organizations_name_not_blank"),
        ),
        sa.CheckConstraint(
            "length(btrim(slug)) > 0",
            name=op.f("ck_organizations_slug_not_blank"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organizations")),
        sa.UniqueConstraint("slug", name=op.f("uq_organizations_slug")),
    )

    # 2. teams
    op.create_table(
        "teams",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=128), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(btrim(name)) > 0",
            name=op.f("ck_teams_name_not_blank"),
        ),
        sa.CheckConstraint(
            "length(btrim(slug)) > 0",
            name=op.f("ck_teams_slug_not_blank"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_teams_organization_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_teams")),
        sa.UniqueConstraint(
            "organization_id",
            "id",
            name=op.f("uq_teams_organization_id_id"),
        ),
        sa.UniqueConstraint(
            "organization_id",
            "slug",
            name=op.f("uq_teams_organization_id_slug"),
        ),
    )
    op.create_index(
        op.f("ix_teams_organization_id"),
        "teams",
        ["organization_id"],
        unique=False,
    )

    # 3. dependencies (composite FK prevents cross-organization team references)
    op.create_table(
        "dependencies",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("team_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("package_name", sa.String(length=255), nullable=False),
        sa.Column(
            "ecosystem",
            sa.String(length=32),
            server_default=sa.text("'PyPI'"),
            nullable=False,
        ),
        sa.Column("installed_version", sa.String(length=128), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(btrim(ecosystem)) > 0",
            name=op.f("ck_dependencies_ecosystem_not_blank"),
        ),
        sa.CheckConstraint(
            "length(btrim(installed_version)) > 0",
            name=op.f("ck_dependencies_installed_version_not_blank"),
        ),
        sa.CheckConstraint(
            "length(btrim(package_name)) > 0",
            name=op.f("ck_dependencies_package_name_not_blank"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "team_id"],
            ["teams.organization_id", "teams.id"],
            name="fk_dependencies_org_team_teams",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dependencies")),
        sa.UniqueConstraint(
            "team_id",
            "ecosystem",
            "package_name",
            "installed_version",
            name=op.f("uq_dependencies_team_id_ecosystem_package_name_installed_version"),
        ),
    )
    op.create_index(
        op.f("ix_dependencies_organization_id"),
        "dependencies",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_dependencies_team_id"),
        "dependencies",
        ["team_id"],
        unique=False,
    )

    # 4. scan_runs
    op.create_table(
        "scan_runs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("dependency_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'running', 'completed', 'partial', 'failed')",
            name=op.f("ck_scan_runs_valid_status"),
        ),
        sa.ForeignKeyConstraint(
            ["dependency_id"],
            ["dependencies.id"],
            name=op.f("fk_scan_runs_dependency_id_dependencies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scan_runs")),
    )
    op.create_index(
        op.f("ix_scan_runs_dependency_id"),
        "scan_runs",
        ["dependency_id"],
        unique=False,
    )

    # 5. raw_api_responses
    op.create_table(
        "raw_api_responses",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("dependency_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column(
            "response_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("status_code", sa.Integer(), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(success = TRUE AND response_json IS NOT NULL AND jsonb_typeof(response_json) IN ('object', 'array')) OR (success = FALSE)",
            name=op.f("ck_raw_api_responses_success_requires_payload"),
        ),
        sa.CheckConstraint(
            "provider IN ('pypi', 'osv', 'github')",
            name=op.f("ck_raw_api_responses_valid_provider"),
        ),
        sa.ForeignKeyConstraint(
            ["dependency_id"],
            ["dependencies.id"],
            name=op.f("fk_raw_api_responses_dependency_id_dependencies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["scan_run_id"],
            ["scan_runs.id"],
            name=op.f("fk_raw_api_responses_scan_run_id_scan_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_raw_api_responses")),
    )
    op.create_index(
        op.f("ix_raw_api_responses_dependency_id"),
        "raw_api_responses",
        ["dependency_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_raw_api_responses_scan_run_id"),
        "raw_api_responses",
        ["scan_run_id"],
        unique=False,
    )

    # 6. package_metadata
    op.create_table(
        "package_metadata",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("dependency_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("latest_version", sa.String(length=128), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source_repository_url", sa.Text(), nullable=True),
        sa.Column("latest_release_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["dependency_id"],
            ["dependencies.id"],
            name=op.f("fk_package_metadata_dependency_id_dependencies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["scan_run_id"],
            ["scan_runs.id"],
            name=op.f("fk_package_metadata_scan_run_id_scan_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_package_metadata")),
    )
    op.create_index(
        op.f("ix_package_metadata_dependency_id"),
        "package_metadata",
        ["dependency_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_package_metadata_scan_run_id"),
        "package_metadata",
        ["scan_run_id"],
        unique=False,
    )

    # 7. vulnerabilities
    op.create_table(
        "vulnerabilities",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("dependency_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("advisory_id", sa.String(length=128), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("severity", sa.String(length=32), nullable=True),
        sa.Column(
            "affected_ranges",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "references",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["dependency_id"],
            ["dependencies.id"],
            name=op.f("fk_vulnerabilities_dependency_id_dependencies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["scan_run_id"],
            ["scan_runs.id"],
            name=op.f("fk_vulnerabilities_scan_run_id_scan_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vulnerabilities")),
    )
    op.create_index(
        op.f("ix_vulnerabilities_dependency_id"),
        "vulnerabilities",
        ["dependency_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_vulnerabilities_scan_run_id"),
        "vulnerabilities",
        ["scan_run_id"],
        unique=False,
    )

    # 8. repository_health
    op.create_table(
        "repository_health",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("dependency_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scan_run_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("repository_url", sa.Text(), nullable=False),
        sa.Column("stars", sa.Integer(), nullable=True),
        sa.Column("forks", sa.Integer(), nullable=True),
        sa.Column("open_issues", sa.Integer(), nullable=True),
        sa.Column("last_pushed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "forks IS NULL OR forks >= 0",
            name=op.f("ck_repository_health_forks_non_negative"),
        ),
        sa.CheckConstraint(
            "open_issues IS NULL OR open_issues >= 0",
            name=op.f("ck_repository_health_open_issues_non_negative"),
        ),
        sa.CheckConstraint(
            "stars IS NULL OR stars >= 0",
            name=op.f("ck_repository_health_stars_non_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["dependency_id"],
            ["dependencies.id"],
            name=op.f("fk_repository_health_dependency_id_dependencies"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["scan_run_id"],
            ["scan_runs.id"],
            name=op.f("fk_repository_health_scan_run_id_scan_runs"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_repository_health")),
    )
    op.create_index(
        op.f("ix_repository_health_dependency_id"),
        "repository_health",
        ["dependency_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_repository_health_scan_run_id"),
        "repository_health",
        ["scan_run_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_repository_health_scan_run_id"), table_name="repository_health")
    op.drop_index(op.f("ix_repository_health_dependency_id"), table_name="repository_health")
    op.drop_table("repository_health")

    op.drop_index(op.f("ix_vulnerabilities_scan_run_id"), table_name="vulnerabilities")
    op.drop_index(op.f("ix_vulnerabilities_dependency_id"), table_name="vulnerabilities")
    op.drop_table("vulnerabilities")

    op.drop_index(op.f("ix_package_metadata_scan_run_id"), table_name="package_metadata")
    op.drop_index(op.f("ix_package_metadata_dependency_id"), table_name="package_metadata")
    op.drop_table("package_metadata")

    op.drop_index(op.f("ix_raw_api_responses_scan_run_id"), table_name="raw_api_responses")
    op.drop_index(op.f("ix_raw_api_responses_dependency_id"), table_name="raw_api_responses")
    op.drop_table("raw_api_responses")

    op.drop_index(op.f("ix_scan_runs_dependency_id"), table_name="scan_runs")
    op.drop_table("scan_runs")

    op.drop_index(op.f("ix_dependencies_team_id"), table_name="dependencies")
    op.drop_index(op.f("ix_dependencies_organization_id"), table_name="dependencies")
    op.drop_table("dependencies")

    op.drop_index(op.f("ix_teams_organization_id"), table_name="teams")
    op.drop_table("teams")

    op.drop_table("organizations")
