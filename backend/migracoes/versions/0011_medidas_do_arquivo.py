"""Guarda as medidas do arquivo FIT e pede de novo os arquivos já lidos, para buscar as deles."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

DAS_VOLTAS = ("fc_maxima", "cadencia_media", "subida_m")


def upgrade() -> None:
    op.add_column("atividades", sa.Column("metricas", postgresql.JSONB(), nullable=True))
    op.add_column("atividades", sa.Column("serie", postgresql.JSONB(), nullable=True))
    op.add_column("atividades", sa.Column("deriva_pct", sa.Float(), nullable=True))
    for coluna in DAS_VOLTAS:
        op.add_column("voltas", sa.Column(coluna, sa.Integer(), nullable=True))
    op.execute(
        "UPDATE atividades SET arquivo_lido_em = NULL, arquivo_tentativas = 0"
        " WHERE origem = 'garmin' AND arquivo_lido_em IS NOT NULL"
    )


def downgrade() -> None:
    for coluna in DAS_VOLTAS:
        op.drop_column("voltas", coluna)
    for coluna in ("deriva_pct", "serie", "metricas"):
        op.drop_column("atividades", coluna)
