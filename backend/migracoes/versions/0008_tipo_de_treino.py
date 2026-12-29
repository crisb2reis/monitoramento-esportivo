"""Guarda o tipo de treino corrigido pela pessoa."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("atividades", sa.Column("tipo_manual", sa.String(), nullable=True))
    op.create_check_constraint(
        "ck_atividades_tipo_manual",
        "atividades",
        "(modalidade = 'corrida' AND tipo_manual IN ('longao', 'rodagem_leve', 'intervalado'))"
        " OR (modalidade = 'pedal' AND tipo_manual IN ('pedal_longo', 'pedal_resistencia'))"
        " OR tipo_manual IS NULL",
    )


def downgrade() -> None:
    op.drop_constraint("ck_atividades_tipo_manual", "atividades")
    op.drop_column("atividades", "tipo_manual")
