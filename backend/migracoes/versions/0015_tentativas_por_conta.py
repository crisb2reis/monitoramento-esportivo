"""conta as tentativas de entrada por nome

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-29 15:00:00

"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # As que existem não dizem de quem são e só valeriam por mais alguns minutos.
    op.execute("DELETE FROM tentativas_de_entrada")
    op.add_column("tentativas_de_entrada", sa.Column("nome_hash", sa.String(), nullable=False))


def downgrade() -> None:
    op.drop_column("tentativas_de_entrada", "nome_hash")
