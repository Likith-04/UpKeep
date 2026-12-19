"""add repository archived flag and partial unique index for active scans

Revision ID: 0003_scan_lock_and_archived
Revises: 0002_dep_identity_history
Create Date: 2026-12-19

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_scan_lock_and_archived"
down_revision: str | Sequence[str] | None = "0002_dep_identity_history"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Nullable: preserves unknown archived state cleanly when unavailable.
    op.add_column(
        "repository_health",
        sa.Column("archived", sa.Boolean(), nullable=True),
    )

    # Database-safe overlapping scan prevention (at most 1 pending/running scan per dependency).
    op.create_index(
        "uq_scan_runs_one_active_per_dependency",
        "scan_runs",
        ["dependency_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'running')"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_scan_runs_one_active_per_dependency",
        table_name="scan_runs",
        postgresql_where=sa.text("status IN ('pending', 'running')"),
    )
    op.drop_column("repository_health", "archived")
