"""Guarda o percurso das atividades e pede de novo os arquivos já lidos, para buscar o deles."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("atividades", sa.Column("percurso", postgresql.JSONB(), nullable=True))
    op.execute(
        "UPDATE atividades SET arquivo_lido_em = NULL, arquivo_tentativas = 0"
        " WHERE origem = 'garmin' AND arquivo_lido_em IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_column("atividades", "percurso")
