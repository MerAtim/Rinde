"""Tope diario de códigos del segundo factor (ADR-0050).

Una tabla aparte de `failed_login_attempts`: estas fallas duran 24 horas e
ingresar bien no las borra. Es nueva y arranca vacía, así que la versión
anterior de la API sigue andando mientras se despliega.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | Sequence[str] | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "two_factor_failures",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_two_factor_failures_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_two_factor_failures")),
    )
    op.create_index(
        "ix_two_factor_failures_user_id_failed_at",
        "two_factor_failures",
        ["user_id", "failed_at"],
    )
    op.create_index("ix_two_factor_failures_failed_at", "two_factor_failures", ["failed_at"])


def downgrade() -> None:
    op.drop_index("ix_two_factor_failures_failed_at", table_name="two_factor_failures")
    op.drop_index("ix_two_factor_failures_user_id_failed_at", table_name="two_factor_failures")
    op.drop_table("two_factor_failures")
