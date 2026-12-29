"""liga a conta do painel a uma conta Google

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-29 17:00:00

"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # As contas que existem continuam com a senha até a pessoa ligar a conta Google dela.
    op.add_column("usuario", sa.Column("google_sub", sa.String(), nullable=True))
    op.create_unique_constraint("uq_usuario_google_sub", "usuario", ["google_sub"])
    op.alter_column("usuario", "nome", nullable=True)
    op.alter_column("usuario", "senha_hash", nullable=True)
    op.create_check_constraint(
        "ck_usuario_google_ou_senha",
        "usuario",
        "num_nonnulls(nome, senha_hash) = CASE WHEN google_sub IS NULL THEN 2 ELSE 0 END",
    )


def downgrade() -> None:
    """Uma conta ligada ao Google fica sem senha válida. Defina outra com o app.redefinir_senha."""
    op.drop_constraint("ck_usuario_google_ou_senha", "usuario", type_="check")
    op.execute(
        "UPDATE usuario SET nome = 'conta-' || id, senha_hash = 'sem senha' WHERE google_sub IS NOT NULL"
    )
    op.alter_column("usuario", "senha_hash", nullable=False)
    op.alter_column("usuario", "nome", nullable=False)
    op.drop_constraint("uq_usuario_google_sub", "usuario", type_="unique")
    op.drop_column("usuario", "google_sub")
