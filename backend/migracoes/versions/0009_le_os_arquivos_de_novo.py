"""Pede de novo os arquivos já lidos, para calcular as melhores marcas deles."""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE atividades SET arquivo_lido_em = NULL, arquivo_tentativas = 0"
        " WHERE origem = 'garmin' AND arquivo_lido_em IS NOT NULL"
    )


def downgrade() -> None:
    pass
