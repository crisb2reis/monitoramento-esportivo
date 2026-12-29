"""Tabelas. Unidades padrão: metros, segundos, watts e bpm. Nulo quer dizer sem dado, nunca zero."""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, Index, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import Integer


class Base(DeclarativeBase):
    pass


class Atividade(Base):
    __tablename__ = "atividades"
    __table_args__ = (
        UniqueConstraint("origem", "id_origem", name="uq_atividades_origem"),
        CheckConstraint("modalidade IN ('corrida', 'pedal')", name="ck_atividades_modalidade"),
        Index("ix_atividades_data", "data_local", "id"),
        Index("ix_atividades_modalidade_data", "modalidade", "data_local"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    origem: Mapped[str]
    id_origem: Mapped[str]
    # Dia no lugar do treino. Não muda com o FUSO_HORARIO.
    data_local: Mapped[date]
    modalidade: Mapped[str]
    nome: Mapped[str]
    distancia_m: Mapped[int]
    duracao_s: Mapped[int]
    fc_media: Mapped[int | None]
    carga: Mapped[float | None]
    potencia_media: Mapped[int | None]
    # Segundos em Z1 a Z5
    zonas_s: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
    # Corrida: segundos por km. Pedal: watts. Um valor a cada trecho_m metros.
    trecho_m: Mapped[int | None]
    trechos: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))


class Dia(Base):
    """Sono e recuperação, na data em que a pessoa acordou."""

    __tablename__ = "dias"
    __table_args__ = (CheckConstraint("CAST(sono_fim AS date) = data", name="ck_dias_data_em_que_acordou"),)

    data: Mapped[date] = mapped_column(primary_key=True)
    origem: Mapped[str]
    sono_s: Mapped[int | None]
    pontuacao_sono: Mapped[int | None]
    # Horário local, sem fuso
    sono_inicio: Mapped[datetime | None]
    sono_fim: Mapped[datetime | None]
    # [{"fase": "leve", "segundos": 1320}, ...] na ordem da noite
    fases: Mapped[list[dict] | None] = mapped_column(JSONB(none_as_null=True))
    hrv_ms: Mapped[int | None]
    hrv_faixa_min: Mapped[int | None]
    hrv_faixa_max: Mapped[int | None]
    fc_repouso: Mapped[int | None]
    body_battery_ao_acordar: Mapped[int | None]


class Mes(Base):
    """Indicadores mensais, no primeiro dia do mês."""

    __tablename__ = "meses"

    mes: Mapped[date] = mapped_column(primary_key=True)
    origem: Mapped[str]
    vo2_corrida: Mapped[float | None]
    vo2_pedal: Mapped[float | None]
    ritmo_leve_s_km: Mapped[int | None]
    potencia_20min: Mapped[int | None]


class Usuario(Base):
    """A pessoa dona do painel. O banco só aceita a linha de id 1."""

    __tablename__ = "usuario"
    __table_args__ = (CheckConstraint("id = 1", name="ck_usuario_unico"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    nome: Mapped[str]
    senha_hash: Mapped[str]
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SessaoDeAcesso(Base):
    """Guarda só o resumo do token. Uma cópia do banco não permite entrar no painel."""

    __tablename__ = "sessoes"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
