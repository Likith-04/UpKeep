"""add organization_join_codes and join_code_attempts tables

Revision ID: 0005_org_join_codes
Revises: 0004_auth_rbac_and_settings
Create Date: 2026-12-20

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_org_join_codes"
down_revision: str | Sequence[str] | None = "0004_auth_rbac_and_settings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "organization_join_codes",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("team_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "max_redemptions",
            sa.Integer(),
            server_default=sa.text("20"),
            nullable=False,
        ),
        sa.Column(
            "redemption_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "max_redemptions >= 1 AND max_redemptions <= 1000",
            name=op.f("ck_organization_join_codes_valid_max_redemptions"),
        ),
        sa.CheckConstraint(
            "redemption_count >= 0 AND redemption_count <= max_redemptions",
            name=op.f("ck_organization_join_codes_valid_redemption_count"),
        ),
        sa.CheckConstraint(
            "expires_at > created_at",
            name=op.f("ck_organization_join_codes_valid_expiration"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_organization_join_codes_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "team_id"],
            ["teams.organization_id", "teams.id"],
            name="fk_org_join_codes_org_team",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_join_codes")),
        sa.UniqueConstraint("code_hash", name="uq_org_join_codes_code_hash"),
    )
    op.create_index(
        "ix_org_join_codes_org_team",
        "organization_join_codes",
        ["organization_id", "team_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organization_join_codes_created_by_user_id"),
        "organization_join_codes",
        ["created_by_user_id"],
        unique=False,
    )

    op.create_table(
        "join_code_attempts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "attempted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_join_code_attempts_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_join_code_attempts")),
    )
    op.create_index(
        "ix_join_code_attempts_user_time",
        "join_code_attempts",
        ["user_id", "attempted_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_join_code_attempts_user_time", table_name="join_code_attempts")
    op.drop_table("join_code_attempts")
    op.drop_index(
        op.f("ix_organization_join_codes_created_by_user_id"),
        table_name="organization_join_codes",
    )
    op.drop_index("ix_org_join_codes_org_team", table_name="organization_join_codes")
    op.drop_table("organization_join_codes")
