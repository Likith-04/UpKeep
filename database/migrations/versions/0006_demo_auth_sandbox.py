"""add demo auth provider, organization is_demo flag, demo_credentials, and demo_login_attempts

Revision ID: 0006_demo_auth_sandbox
Revises: 0005_org_join_codes
Create Date: 2026-12-20

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_demo_auth_sandbox"
down_revision: str | Sequence[str] | None = "0005_org_join_codes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        op.f("ck_users_valid_auth_provider"),
        "users",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_users_valid_auth_provider"),
        "users",
        "auth_provider IN ('google', 'demo')",
    )

    op.add_column(
        "organizations",
        sa.Column(
            "is_demo",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )

    op.create_table(
        "demo_credentials",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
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
            "length(btrim(password_hash)) > 0",
            name=op.f("ck_demo_credentials_hash_not_blank"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_demo_credentials_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_demo_credentials")),
    )

    op.create_table(
        "demo_login_attempts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("email_hash", sa.String(length=64), nullable=False),
        sa.Column("source_key", sa.String(length=64), nullable=False),
        sa.Column(
            "attempted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_demo_login_attempts")),
    )
    op.create_index(
        "ix_demo_login_attempts_email_time",
        "demo_login_attempts",
        ["email_hash", "attempted_at"],
        unique=False,
    )
    op.create_index(
        "ix_demo_login_attempts_source_time",
        "demo_login_attempts",
        ["source_key", "attempted_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_demo_login_attempts_source_time", table_name="demo_login_attempts")
    op.drop_index("ix_demo_login_attempts_email_time", table_name="demo_login_attempts")
    op.drop_table("demo_login_attempts")
    op.drop_table("demo_credentials")
    op.drop_column("organizations", "is_demo")
    op.drop_constraint(
        op.f("ck_users_valid_auth_provider"),
        "users",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_users_valid_auth_provider"),
        "users",
        "auth_provider IN ('google')",
    )
