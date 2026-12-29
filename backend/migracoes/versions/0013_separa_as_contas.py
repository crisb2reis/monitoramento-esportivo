"""separa os dados por conta

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-29 11:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PAPEL = "painel_conta"
CONTA_ATUAL = "(current_setting('app.usuario_id'))::integer"

# Tabelas em que a conta entra na chave primária, com o resto da chave
NA_CHAVE = {
    "noites": "data",
    "hrv": "data",
    "resumos_diarios": "data",
    "meses": "mes",
    "progresso_da_sincronizacao": "tipo",
}
COM_ID = ("atividades", "provas", "metas", "treinos_planejados", "sincronizacoes")
DA_ATIVIDADE = {"voltas": "ix_voltas_conta", "melhores_marcas": "ix_melhores_marcas_conta"}
IMPORTADAS = ("noites", "hrv", "resumos_diarios", "meses", "atividades")
POR_CONTA = (*NA_CHAVE, *COM_ID, *DA_ATIVIDADE, "conexao_garmin")

# Índice, tabela e colunas. A conta passa a vir primeiro.
INDICES = (
    ("ix_atividades_data", "atividades", ["data_local", "id"]),
    ("ix_atividades_modalidade_data", "atividades", ["modalidade", "data_local"]),
    ("ix_melhores_marcas_medida", "melhores_marcas", ["medida", "referencia", "valor"]),
    ("ix_treinos_planejados_data", "treinos_planejados", ["data", "id"]),
    ("ix_sincronizacoes_iniciada_em", "sincronizacoes", ["iniciada_em"]),
)
UNICAS = (
    ("uq_atividades_origem", "atividades", ["origem", "id_origem"]),
    ("uq_metas_ano_medida", "metas", ["ano", "medida"]),
)


def upgrade() -> None:
    op.drop_constraint("ck_usuario_unico", "usuario", type_="check")
    op.create_unique_constraint("uq_usuario_nome", "usuario", ["nome"])
    op.execute("CREATE SEQUENCE usuario_id_seq AS integer OWNED BY usuario.id")
    op.execute("ALTER TABLE usuario ALTER COLUMN id SET DEFAULT nextval('usuario_id_seq')")
    op.execute("SELECT setval('usuario_id_seq', coalesce(max(id), 0) + 1, false) FROM usuario")

    # Sem conta, só há dados fictícios, que voltam quando ela for criada. Um dado real sem conta não
    # deveria existir: ele fica, e a migração para no NOT NULL em vez de apagá-lo.
    for tabela in IMPORTADAS:
        op.execute(f"DELETE FROM {tabela} WHERE origem = 'ficticio' AND NOT EXISTS (SELECT FROM usuario)")

    # Até aqui só podia haver uma conta, e tudo é dela.
    for tabela in (*POR_CONTA, "sessoes"):
        op.add_column(tabela, sa.Column("usuario_id", sa.Integer(), nullable=True))
        op.execute(f"UPDATE {tabela} SET usuario_id = (SELECT id FROM usuario)")
        op.alter_column(tabela, "usuario_id", nullable=False)
        if tabela != "sessoes":
            op.alter_column(tabela, "usuario_id", server_default=sa.text(CONTA_ATUAL))
        if tabela not in DA_ATIVIDADE:
            op.create_foreign_key(
                f"{tabela}_usuario_id_fkey", tabela, "usuario", ["usuario_id"], ["id"], ondelete="CASCADE"
            )
    op.create_index("ix_sessoes_usuario_id", "sessoes", ["usuario_id"])
    op.create_index("ix_provas_conta", "provas", ["usuario_id"])

    for tabela, resto in NA_CHAVE.items():
        op.drop_constraint(f"{tabela}_pkey", tabela, type_="primary")
        op.create_primary_key(f"{tabela}_pkey", tabela, ["usuario_id", resto])
    op.drop_constraint("ck_conexao_garmin_unica", "conexao_garmin", type_="check")
    op.drop_constraint("conexao_garmin_pkey", "conexao_garmin", type_="primary")
    op.drop_column("conexao_garmin", "id")
    op.create_primary_key("conexao_garmin_pkey", "conexao_garmin", ["usuario_id"])

    for nome, tabela, colunas in INDICES:
        op.drop_index(nome, table_name=tabela)
        op.create_index(nome, tabela, ["usuario_id", *colunas])
    for nome, tabela, colunas in UNICAS:
        op.drop_constraint(nome, tabela, type_="unique")
        op.create_unique_constraint(nome, tabela, ["usuario_id", *colunas])

    # A conta de uma volta ou marca é sempre a da atividade.
    op.create_unique_constraint("uq_atividades_conta", "atividades", ["usuario_id", "id"])
    for tabela, indice in DA_ATIVIDADE.items():
        op.drop_constraint(f"{tabela}_atividade_id_fkey", tabela, type_="foreignkey")
        op.create_foreign_key(
            f"fk_{tabela}_atividade",
            tabela,
            "atividades",
            ["usuario_id", "atividade_id"],
            ["usuario_id", "id"],
            ondelete="CASCADE",
        )
        op.create_index(indice, tabela, ["usuario_id", "atividade_id"])

    # O papel vale para o servidor inteiro, então pode já existir por causa de outro banco.
    op.execute(f"""
        DO $$ BEGIN
            CREATE ROLE {PAPEL} NOLOGIN;
        EXCEPTION WHEN duplicate_object OR unique_violation THEN NULL;
        END $$
    """)
    op.execute(f"GRANT {PAPEL} TO CURRENT_USER")
    op.execute(f"GRANT USAGE ON SCHEMA public TO {PAPEL}")
    op.execute(f"GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO {PAPEL}")
    for tabela in (*POR_CONTA, "sessoes", "usuario", "tentativas_de_entrada"):
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {tabela} TO {PAPEL}")
    for tabela, coluna in (*((t, "usuario_id") for t in (*POR_CONTA, "sessoes")), ("usuario", "id")):
        op.execute(f"ALTER TABLE {tabela} ENABLE ROW LEVEL SECURITY")
        op.execute(f"CREATE POLICY da_conta ON {tabela} TO {PAPEL} USING ({coluna} = {CONTA_ATUAL})")


def downgrade() -> None:
    """Só com até uma conta: a versão anterior não sabe separar os dados de duas."""
    op.execute("""
        DO $$ BEGIN
            IF (SELECT count(*) FROM usuario) > 1 THEN
                RAISE EXCEPTION 'A versão anterior só aceita uma conta';
            END IF;
        END $$
    """)
    for tabela in (*POR_CONTA, "sessoes", "usuario"):
        op.execute(f"DROP POLICY da_conta ON {tabela}")
        op.execute(f"ALTER TABLE {tabela} DISABLE ROW LEVEL SECURITY")
    for tabela in (*POR_CONTA, "sessoes", "usuario", "tentativas_de_entrada"):
        op.execute(f"REVOKE ALL ON {tabela} FROM {PAPEL}")
    op.execute(f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {PAPEL}")
    op.execute(f"REVOKE ALL ON SCHEMA public FROM {PAPEL}")
    # O papel fica: outro banco do mesmo servidor pode estar usando.

    for tabela, indice in DA_ATIVIDADE.items():
        op.drop_index(indice, table_name=tabela)
        op.drop_constraint(f"fk_{tabela}_atividade", tabela, type_="foreignkey")
        op.create_foreign_key(
            f"{tabela}_atividade_id_fkey", tabela, "atividades", ["atividade_id"], ["id"], ondelete="CASCADE"
        )
    op.drop_constraint("uq_atividades_conta", "atividades", type_="unique")
    for nome, tabela, colunas in UNICAS:
        op.drop_constraint(nome, tabela, type_="unique")
        op.create_unique_constraint(nome, tabela, colunas)
    for nome, tabela, colunas in INDICES:
        op.drop_index(nome, table_name=tabela)
        op.create_index(nome, tabela, colunas)

    op.add_column("conexao_garmin", sa.Column("id", sa.Integer(), nullable=False, server_default="1"))
    op.alter_column("conexao_garmin", "id", server_default=None)
    op.drop_constraint("conexao_garmin_pkey", "conexao_garmin", type_="primary")
    op.create_primary_key("conexao_garmin_pkey", "conexao_garmin", ["id"])
    op.create_check_constraint("ck_conexao_garmin_unica", "conexao_garmin", "id = 1")
    for tabela, resto in NA_CHAVE.items():
        op.drop_constraint(f"{tabela}_pkey", tabela, type_="primary")
        op.create_primary_key(f"{tabela}_pkey", tabela, [resto])
    op.drop_index("ix_provas_conta", table_name="provas")
    op.drop_index("ix_sessoes_usuario_id", table_name="sessoes")
    for tabela in (*POR_CONTA, "sessoes"):
        op.drop_column(tabela, "usuario_id")

    op.execute("ALTER TABLE usuario ALTER COLUMN id DROP DEFAULT")
    op.execute("DROP SEQUENCE usuario_id_seq")
    op.drop_constraint("uq_usuario_nome", "usuario", type_="unique")
    op.execute("UPDATE usuario SET id = 1")
    op.create_check_constraint("ck_usuario_unico", "usuario", "id = 1")
