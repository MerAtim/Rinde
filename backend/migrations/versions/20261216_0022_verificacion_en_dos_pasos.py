"""Verificación en dos pasos con TOTP (ADR-0038).

Tres columnas en `users`, todas opcionales: las cuentas existentes siguen
entrando solo con la contraseña hasta que activen el segundo factor. Los
secretos se guardan cifrados con AES-GCM; la base nunca los tiene en claro.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0022"
down_revision: str | Sequence[str] | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("totp_secret", sa.LargeBinary(), nullable=True))
    op.add_column("users", sa.Column("totp_pending_secret", sa.LargeBinary(), nullable=True))
    op.add_column("users", sa.Column("totp_last_step", sa.BigInteger(), nullable=True))
    op.create_check_constraint(
        op.f("ck_users_totp_step_matches_secret"),
        "users",
        "(totp_secret IS NULL) = (totp_last_step IS NULL)",
    )
    op.create_check_constraint(
        op.f("ck_users_totp_step_not_negative"), "users", "totp_last_step >= 0"
    )
    op.create_check_constraint(
        op.f("ck_users_demo_without_totp"),
        "users",
        "demo_expires_at IS NULL OR (totp_secret IS NULL AND totp_pending_secret IS NULL)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_users_demo_without_totp"), "users", type_="check")
    op.drop_constraint(op.f("ck_users_totp_step_not_negative"), "users", type_="check")
    op.drop_constraint(op.f("ck_users_totp_step_matches_secret"), "users", type_="check")
    op.drop_column("users", "totp_last_step")
    op.drop_column("users", "totp_pending_secret")
    op.drop_column("users", "totp_secret")
