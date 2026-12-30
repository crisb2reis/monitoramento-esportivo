"""prepara o painel para clientes: assinaturas, suspensão e administração

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-30 09:00:00

"""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

PAPEL = "painel_conta"
USUARIO_DA_API = "painel_api"
# O que uma conta identificada pode mudar nela mesma. Nunca se é administradora nem se está suspensa.
DA_PROPRIA_CONTA = "google_sub, nome, senha_hash, email"
DA_ADMINISTRACAO = "email, ultima_entrada_em, suspensa_em"


def upgrade() -> None:
    op.add_column("usuario", sa.Column("email", sa.String(), nullable=True))
    op.add_column("usuario", sa.Column("admin", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("usuario", sa.Column("suspensa_em", sa.DateTime(timezone=True), nullable=True))
    op.add_column("usuario", sa.Column("ultima_entrada_em", sa.DateTime(timezone=True), nullable=True))
    # Até aqui só havia uma conta, a de quem instalou o painel.
    op.execute("UPDATE usuario SET admin = true WHERE id = (SELECT min(id) FROM usuario)")
    op.execute(
        "UPDATE usuario u SET ultima_entrada_em ="
        " (SELECT max(criada_em) FROM sessoes s WHERE s.usuario_id = u.id)"
    )

    instante = sa.DateTime(timezone=True)
    op.create_table(
        "assinaturas",
        sa.Column("usuario_id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("plano", sa.String(), nullable=False),
        sa.Column("modalidade", sa.String(), nullable=True),
        sa.Column("situacao", sa.String(), nullable=False, server_default="ativa"),
        sa.Column("valida_ate", sa.Date(), nullable=True),
        sa.Column("criada_em", instante, nullable=False, server_default=sa.func.now()),
        sa.Column("atualizada_em", instante, nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "plano IN ('teste', 'um_esporte', 'dois_esportes', 'dois_esportes_anual')",
            name="ck_assinaturas_plano",
        ),
        sa.CheckConstraint("modalidade IN ('corrida', 'pedal')", name="ck_assinaturas_modalidade"),
        sa.CheckConstraint(
            "(plano = 'um_esporte') = (modalidade IS NOT NULL)", name="ck_assinaturas_um_esporte"
        ),
        sa.CheckConstraint("situacao IN ('ativa', 'pendente', 'cancelada')", name="ck_assinaturas_situacao"),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuario.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("usuario_id"),
    )
    op.create_table(
        "acoes_da_administracao",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("cliente_id", sa.Integer(), nullable=False),
        sa.Column("admin_id", sa.Integer(), nullable=True),
        sa.Column("em", instante, nullable=False, server_default=sa.func.now()),
        sa.Column("acao", sa.String(), nullable=False),
        sa.Column("detalhe", sa.String(), nullable=True),
        sa.CheckConstraint("acao IN ('plano', 'suspensao', 'reativacao')", name="ck_acoes_acao"),
        sa.ForeignKeyConstraint(["cliente_id"], ["usuario.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["admin_id"], ["usuario.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_acoes_cliente", "acoes_da_administracao", ["cliente_id", "id"])

    op.execute(f"REVOKE INSERT, UPDATE ON usuario FROM {PAPEL}")
    op.execute(f"GRANT UPDATE ({DA_PROPRIA_CONTA}) ON usuario TO {PAPEL}")
    op.execute(f"GRANT UPDATE ({DA_ADMINISTRACAO}) ON usuario TO {USUARIO_DA_API}")
    op.execute(f"GRANT SELECT ON assinaturas TO {PAPEL}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON assinaturas TO {USUARIO_DA_API}")
    op.execute(f"GRANT SELECT, INSERT ON acoes_da_administracao TO {USUARIO_DA_API}")
    op.execute(f"GRANT USAGE ON SEQUENCE acoes_da_administracao_id_seq TO {USUARIO_DA_API}")
    for tabela in ("assinaturas", "acoes_da_administracao"):
        op.execute(f"ALTER TABLE {tabela} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY da_administracao ON {tabela} TO {USUARIO_DA_API} USING (true)")
    op.execute(
        f"CREATE POLICY da_conta ON assinaturas TO {PAPEL}"
        " USING (usuario_id = (current_setting('app.usuario_id'))::integer)"
    )


def downgrade() -> None:
    """Perde os planos, os e-mails e o histórico. Recusa com alguém suspenso, que voltaria a entrar."""
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM usuario WHERE suspensa_em IS NOT NULL) THEN
                RAISE EXCEPTION 'A versão anterior não conhece a suspensão. Reative ou apague as contas';
            END IF;
        END $$
    """)
    op.drop_table("acoes_da_administracao")
    op.drop_table("assinaturas")
    op.execute(f"REVOKE UPDATE ({DA_ADMINISTRACAO}) ON usuario FROM {USUARIO_DA_API}")
    op.execute(f"REVOKE UPDATE ({DA_PROPRIA_CONTA}) ON usuario FROM {PAPEL}")
    op.execute(f"GRANT INSERT, UPDATE ON usuario TO {PAPEL}")
    for coluna in ("ultima_entrada_em", "suspensa_em", "admin", "email"):
        op.drop_column("usuario", coluna)
