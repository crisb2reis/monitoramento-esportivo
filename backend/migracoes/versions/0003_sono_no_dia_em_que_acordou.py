"""Garante que cada noite fique na data em que a pessoa acordou."""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_check_constraint("ck_dias_data_em_que_acordou", "dias", "CAST(sono_fim AS date) = data")


def downgrade() -> None:
    op.drop_constraint("ck_dias_data_em_que_acordou", "dias", type_="check")
