"""Guarda o progresso da sincronização e aceita atividade sem distância."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "progresso_da_sincronizacao",
        sa.Column("tipo", sa.String(), primary_key=True),
        sa.Column("de", sa.Date(), nullable=False),
        sa.Column("ate", sa.Date(), nullable=False),
        sa.Column("recusas", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint("de <= ate", name="ck_progresso_periodo"),
    )
    op.add_column("sincronizacoes", sa.Column("mensagem", sa.String(), nullable=True))
    op.add_column("conexao_garmin", sa.Column("pedida_em", sa.DateTime(timezone=True), nullable=True))
    op.add_column("atividades", sa.Column("arquivo_lido_em", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "atividades", sa.Column("arquivo_tentativas", sa.Integer(), server_default="0", nullable=False)
    )
    op.alter_column("atividades", "distancia_m", nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM atividades WHERE distancia_m IS NULL")
    op.alter_column("atividades", "distancia_m", nullable=False)
    op.drop_column("atividades", "arquivo_tentativas")
    op.drop_column("atividades", "arquivo_lido_em")
    op.drop_column("conexao_garmin", "pedida_em")
    op.drop_column("sincronizacoes", "mensagem")
    op.drop_table("progresso_da_sincronizacao")
