"""cria o usuário da API, sem poder de administrador

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-29 13:00:00

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PAPEL = "painel_conta"
USUARIO_DA_API = "painel_api"

# O que a API faz antes de saber de quem é o pedido. As tabelas com dados da pessoa ficam de fora.
NA_ENTRADA = {
    "usuario": "SELECT, INSERT, UPDATE (senha_hash)",
    "sessoes": "SELECT, INSERT, DELETE",
    "tentativas_de_entrada": "SELECT, INSERT, DELETE",
}
CONTADORES = "usuario_id_seq, tentativas_de_entrada_id_seq"


def upgrade() -> None:
    # Sem senha, ele ainda não entra: quem a define é o app.acesso. Como o papel, vale para o servidor
    # inteiro. NOINHERIT: ele só alcança os dados depois de trocar para o papel, que exige a conta.
    op.execute(f"""
        DO $$ BEGIN
            CREATE ROLE {USUARIO_DA_API} NOLOGIN NOINHERIT;
        EXCEPTION WHEN duplicate_object OR unique_violation THEN NULL;
        END $$
    """)
    op.execute(f"GRANT {PAPEL} TO {USUARIO_DA_API} WITH INHERIT FALSE, SET TRUE")
    op.execute(f"GRANT USAGE ON SCHEMA public TO {USUARIO_DA_API}")
    op.execute(f"GRANT USAGE ON SEQUENCE {CONTADORES} TO {USUARIO_DA_API}")
    for tabela, acoes in NA_ENTRADA.items():
        op.execute(f"GRANT {acoes} ON {tabela} TO {USUARIO_DA_API}")
    for tabela in ("usuario", "sessoes"):
        op.execute(f"CREATE POLICY da_entrada ON {tabela} TO {USUARIO_DA_API} USING (true)")


def downgrade() -> None:
    for tabela in ("usuario", "sessoes"):
        op.execute(f"DROP POLICY da_entrada ON {tabela}")
    op.execute(f"REVOKE ALL ON {', '.join(NA_ENTRADA)} FROM {USUARIO_DA_API}")
    op.execute(f"REVOKE ALL (senha_hash) ON usuario FROM {USUARIO_DA_API}")
    op.execute(f"REVOKE ALL ON SEQUENCE {CONTADORES} FROM {USUARIO_DA_API}")
    op.execute(f"REVOKE ALL ON SCHEMA public FROM {USUARIO_DA_API}")
    # O usuário fica: outro banco do mesmo servidor pode estar usando.
