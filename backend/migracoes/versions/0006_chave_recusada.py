"""Guarda quando o Garmin recusou a chave, para o painel avisar."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conexao_garmin", sa.Column("recusada_em", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("conexao_garmin", "recusada_em")
