"""guarda os pagamentos das assinaturas

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-30 09:00:00

"""

import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

PAPEL = "painel_conta"
USUARIO_DA_API = "painel_api"
CONTA_ATUAL = "(current_setting('app.usuario_id'))::integer"
INSTANTE = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "pagamentos",
        sa.Column("referencia", sa.String(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), server_default=sa.text(CONTA_ATUAL), nullable=False),
        sa.Column("plano", sa.String(), nullable=False),
        sa.Column("modalidade", sa.String(), nullable=True),
        sa.Column("centavos", sa.Integer(), nullable=False),
        sa.Column("situacao", sa.String(), server_default="pendente", nullable=False),
        sa.Column("ordem", sa.String(), nullable=False),
        sa.Column("endereco", sa.String(), nullable=False),
        sa.Column("criado_em", INSTANTE, server_default=sa.func.now(), nullable=False),
        sa.Column("pago_em", INSTANTE, nullable=True),
        sa.Column("vale_de", sa.Date(), nullable=True),
        sa.Column("vale_ate", sa.Date(), nullable=True),
        sa.Column("plano_antes", sa.String(), nullable=True),
        sa.Column("modalidade_antes", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("referencia"),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuario.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("ordem", name="uq_pagamentos_ordem"),
        sa.CheckConstraint(
            "plano IN ('um_esporte', 'dois_esportes', 'dois_esportes_anual')", name="ck_pagamentos_plano"
        ),
        sa.CheckConstraint(
            "CASE WHEN plano = 'um_esporte' THEN coalesce(modalidade IN ('corrida', 'pedal'), false)"
            " ELSE modalidade IS NULL END",
            name="ck_pagamentos_modalidade",
        ),
        sa.CheckConstraint("centavos > 0", name="ck_pagamentos_valor"),
        sa.CheckConstraint(
            "situacao IN ('pendente', 'pago', 'cancelado', 'estornado')", name="ck_pagamentos_situacao"
        ),
        sa.CheckConstraint(
            "num_nonnulls(pago_em, vale_de, vale_ate) IN (0, 3)"
            " AND (situacao <> 'pago' OR pago_em IS NOT NULL)",
            name="ck_pagamentos_periodo",
        ),
    )
    op.create_index("ix_pagamentos_conta", "pagamentos", ["usuario_id", "criado_em"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON pagamentos TO {PAPEL}")
    op.execute("ALTER TABLE pagamentos ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY da_conta ON pagamentos TO {PAPEL} USING (usuario_id = {CONTA_ATUAL})")
    # O aviso do Mercado Pago chega sem conta. A API só descobre de quem é o pagamento, e nada mais.
    op.execute(f"GRANT SELECT (ordem, usuario_id) ON pagamentos TO {USUARIO_DA_API}")
    op.execute(f"CREATE POLICY do_aviso ON pagamentos FOR SELECT TO {USUARIO_DA_API} USING (true)")


def downgrade() -> None:
    op.drop_table("pagamentos")
