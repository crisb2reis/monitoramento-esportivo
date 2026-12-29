"""completa o armazenamento

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-29 00:53:57.846394

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "conexao_garmin",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("chave_cifrada", sa.LargeBinary(), nullable=False),
        sa.Column("vence_em", sa.Date(), nullable=False),
        sa.Column(
            "cadastrada_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("id = 1", name="ck_conexao_garmin_unica"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "hrv",
        sa.Column("data", sa.Date(), nullable=False),
        sa.Column("media_ms", sa.Integer(), nullable=True),
        sa.Column("faixa_min", sa.Integer(), nullable=True),
        sa.Column("faixa_max", sa.Integer(), nullable=True),
        sa.Column("origem", sa.String(), nullable=False),
        sa.Column("calculados", postgresql.ARRAY(sa.String()), server_default="{}", nullable=False),
        sa.PrimaryKeyConstraint("data"),
    )
    op.create_table(
        "metas",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ano", sa.Integer(), nullable=False),
        sa.Column("medida", sa.String(), nullable=False),
        sa.Column("alvo", sa.Integer(), nullable=False),
        sa.Column("sono_minimo_s", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "(medida = 'noites_de_sono') = (sono_minimo_s IS NOT NULL)", name="ck_metas_sono_minimo"
        ),
        sa.CheckConstraint(
            "medida IN ('distancia_corrida', 'distancia_pedal', 'noites_de_sono')", name="ck_metas_medida"
        ),
        sa.CheckConstraint("alvo > 0", name="ck_metas_alvo_positivo"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ano", "medida", name="uq_metas_ano_medida"),
    )
    op.create_table(
        "noites",
        sa.Column("data", sa.Date(), nullable=False),
        sa.Column("duracao_s", sa.Integer(), nullable=True),
        sa.Column("pontuacao", sa.Integer(), nullable=True),
        sa.Column("inicio", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fim", sa.DateTime(timezone=True), nullable=True),
        sa.Column("desvio_utc_min", sa.Integer(), nullable=True),
        sa.Column("fases", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column("origem", sa.String(), nullable=False),
        sa.Column("calculados", postgresql.ARRAY(sa.String()), server_default="{}", nullable=False),
        sa.CheckConstraint(
            "CAST((fim AT TIME ZONE 'UTC') + desvio_utc_min * INTERVAL '1 minute' AS date) = data",
            name="ck_noites_data_em_que_acordou",
        ),
        sa.CheckConstraint(
            "(inicio IS NULL AND fim IS NULL) = (desvio_utc_min IS NULL)", name="ck_noites_horario_com_desvio"
        ),
        sa.PrimaryKeyConstraint("data"),
    )
    op.create_table(
        "provas",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nome", sa.String(), nullable=False),
        sa.Column("data", sa.Date(), nullable=False),
        sa.Column("distancia_m", sa.Integer(), nullable=False),
        sa.Column("tempo_desejado_s", sa.Integer(), nullable=False),
        sa.CheckConstraint("distancia_m > 0 AND tempo_desejado_s > 0", name="ck_provas_valores_positivos"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "resumos_diarios",
        sa.Column("data", sa.Date(), nullable=False),
        sa.Column("fc_repouso", sa.Integer(), nullable=True),
        sa.Column("body_battery_ao_acordar", sa.Integer(), nullable=True),
        sa.Column("origem", sa.String(), nullable=False),
        sa.Column("calculados", postgresql.ARRAY(sa.String()), server_default="{}", nullable=False),
        sa.PrimaryKeyConstraint("data"),
    )
    op.create_table(
        "sincronizacoes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("iniciada_em", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("terminada_em", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resultado", sa.String(), nullable=True),
        sa.Column("itens", sa.Integer(), server_default="0", nullable=False),
        sa.CheckConstraint(
            "resultado IN ('sucesso', 'parcial', 'falha')", name="ck_sincronizacoes_resultado"
        ),
        sa.CheckConstraint("(terminada_em IS NULL) = (resultado IS NULL)", name="ck_sincronizacoes_fim"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_sincronizacoes_iniciada_em", "sincronizacoes", ["iniciada_em"], unique=False)
    op.create_table(
        "melhores_marcas",
        sa.Column("atividade_id", sa.Integer(), nullable=False),
        sa.Column("medida", sa.String(), nullable=False),
        sa.Column("referencia", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("valor", sa.Integer(), nullable=False),
        sa.CheckConstraint("medida IN ('tempo', 'potencia')", name="ck_melhores_marcas_medida"),
        sa.ForeignKeyConstraint(["atividade_id"], ["atividades.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("atividade_id", "medida", "referencia"),
    )
    op.create_index(
        "ix_melhores_marcas_medida", "melhores_marcas", ["medida", "referencia", "valor"], unique=False
    )
    op.create_table(
        "voltas",
        sa.Column("atividade_id", sa.Integer(), nullable=False),
        sa.Column("numero", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("distancia_m", sa.Integer(), nullable=False),
        sa.Column("duracao_s", sa.Integer(), nullable=False),
        sa.Column("fc_media", sa.Integer(), nullable=True),
        sa.Column("potencia_media", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["atividade_id"], ["atividades.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("atividade_id", "numero"),
    )
    # Só havia dados fictícios, com horários de São Paulo.
    op.execute("""
        INSERT INTO noites (data, origem, duracao_s, pontuacao, inicio, fim, desvio_utc_min, fases)
        SELECT data, origem, sono_s, pontuacao_sono,
               (sono_inicio + INTERVAL '3 hours') AT TIME ZONE 'UTC',
               (sono_fim + INTERVAL '3 hours') AT TIME ZONE 'UTC',
               CASE WHEN sono_inicio IS NULL AND sono_fim IS NULL THEN NULL ELSE -180 END, fases
        FROM dias
    """)
    op.execute("""
        INSERT INTO hrv (data, origem, media_ms, faixa_min, faixa_max)
        SELECT data, origem, hrv_ms, hrv_faixa_min, hrv_faixa_max FROM dias
    """)
    op.execute("""
        INSERT INTO resumos_diarios (data, origem, fc_repouso, body_battery_ao_acordar)
        SELECT data, origem, fc_repouso, body_battery_ao_acordar FROM dias
    """)
    op.drop_table("dias")
    op.add_column("atividades", sa.Column("inicio", sa.DateTime(timezone=True), nullable=True))
    op.add_column("atividades", sa.Column("desvio_utc_min", sa.Integer(), nullable=True))
    op.add_column(
        "atividades",
        sa.Column("calculados", postgresql.ARRAY(sa.String()), server_default="{}", nullable=False),
    )
    op.add_column(
        "meses", sa.Column("calculados", postgresql.ARRAY(sa.String()), server_default="{}", nullable=False)
    )
    op.create_check_constraint("ck_atividades_cinco_zonas", "atividades", "cardinality(zonas_s) = 5")
    op.create_check_constraint(
        "ck_atividades_inicio_com_desvio", "atividades", "(inicio IS NULL) = (desvio_utc_min IS NULL)"
    )
    op.create_check_constraint(
        "ck_atividades_data_local",
        "atividades",
        "CAST((inicio AT TIME ZONE 'UTC') + desvio_utc_min * INTERVAL '1 minute' AS date) = data_local",
    )


def downgrade() -> None:
    op.drop_constraint("ck_atividades_data_local", "atividades", type_="check")
    op.drop_constraint("ck_atividades_inicio_com_desvio", "atividades", type_="check")
    op.drop_constraint("ck_atividades_cinco_zonas", "atividades", type_="check")
    op.drop_column("meses", "calculados")
    op.drop_column("atividades", "calculados")
    op.drop_column("atividades", "desvio_utc_min")
    op.drop_column("atividades", "inicio")
    op.create_table(
        "dias",
        sa.Column("data", sa.DATE(), autoincrement=False, nullable=False),
        sa.Column("origem", sa.VARCHAR(), autoincrement=False, nullable=False),
        sa.Column("sono_s", sa.INTEGER(), autoincrement=False, nullable=True),
        sa.Column("pontuacao_sono", sa.INTEGER(), autoincrement=False, nullable=True),
        sa.Column("sono_inicio", postgresql.TIMESTAMP(), autoincrement=False, nullable=True),
        sa.Column("sono_fim", postgresql.TIMESTAMP(), autoincrement=False, nullable=True),
        sa.Column("fases", postgresql.JSONB(astext_type=sa.Text()), autoincrement=False, nullable=True),
        sa.Column("hrv_ms", sa.INTEGER(), autoincrement=False, nullable=True),
        sa.Column("hrv_faixa_min", sa.INTEGER(), autoincrement=False, nullable=True),
        sa.Column("hrv_faixa_max", sa.INTEGER(), autoincrement=False, nullable=True),
        sa.Column("fc_repouso", sa.INTEGER(), autoincrement=False, nullable=True),
        sa.Column("body_battery_ao_acordar", sa.INTEGER(), autoincrement=False, nullable=True),
        sa.CheckConstraint("sono_fim::date = data", name=op.f("ck_dias_data_em_que_acordou")),
        sa.PrimaryKeyConstraint("data", name=op.f("dias_pkey")),
    )
    op.execute("""
        INSERT INTO dias
        SELECT data, COALESCE(n.origem, h.origem, r.origem), n.duracao_s, n.pontuacao,
               (n.inicio AT TIME ZONE 'UTC') + n.desvio_utc_min * INTERVAL '1 minute',
               (n.fim AT TIME ZONE 'UTC') + n.desvio_utc_min * INTERVAL '1 minute',
               n.fases, h.media_ms, h.faixa_min, h.faixa_max, r.fc_repouso, r.body_battery_ao_acordar
        FROM noites n FULL JOIN hrv h USING (data) FULL JOIN resumos_diarios r USING (data)
    """)
    op.drop_table("voltas")
    op.drop_index("ix_melhores_marcas_medida", table_name="melhores_marcas")
    op.drop_table("melhores_marcas")
    op.drop_index("ix_sincronizacoes_iniciada_em", table_name="sincronizacoes")
    op.drop_table("sincronizacoes")
    op.drop_table("resumos_diarios")
    op.drop_table("provas")
    op.drop_table("noites")
    op.drop_table("metas")
    op.drop_table("hrv")
    op.drop_table("conexao_garmin")
