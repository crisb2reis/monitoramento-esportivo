"""Cria a planilha de treino da pessoa."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "treinos_planejados",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("data", sa.Date(), nullable=False),
        sa.Column("modalidade", sa.String(), nullable=False),
        sa.Column("nome", sa.String(), nullable=False),
        sa.Column("distancia_m", sa.Integer(), nullable=True),
        sa.Column("duracao_s", sa.Integer(), nullable=True),
        sa.Column("observacoes", sa.String(), nullable=True),
        sa.CheckConstraint("modalidade IN ('corrida', 'pedal')", name="ck_treinos_planejados_modalidade"),
        sa.CheckConstraint("distancia_m > 0 AND duracao_s > 0", name="ck_treinos_planejados_positivos"),
    )
    op.create_index("ix_treinos_planejados_data", "treinos_planejados", ["data", "id"])


def downgrade() -> None:
    op.drop_table("treinos_planejados")
