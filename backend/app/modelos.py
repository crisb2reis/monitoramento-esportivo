"""Tabelas. Unidades padrão: metros, segundos, watts e bpm. Nulo quer dizer sem dado, nunca zero.

Instantes ficam em UTC. O dia do treino ou da noite, no lugar onde aconteceu, fica em uma coluna à parte.
"""

from datetime import date, datetime
from typing import Annotated

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import Integer

Instante = Annotated[datetime, mapped_column(DateTime(timezone=True))]


class Base(DeclarativeBase):
    pass


# O dia escrito à parte precisa ser o mesmo que o instante mostra no relógio do lugar.
def dia_confere(instante: str, dia: str, nome: str) -> CheckConstraint:
    local = f"({instante} AT TIME ZONE 'UTC') + desvio_utc_min * INTERVAL '1 minute'"
    return CheckConstraint(f"CAST({local} AS date) = {dia}", name=nome)


# O papel do PostgreSQL usado depois de identificar a conta. As regras das linhas valem para ele.
PAPEL = "painel_conta"
# O próprio banco preenche a dona da linha. Sem conta identificada, ele recusa a gravação.
CONTA_ATUAL = text("(current_setting('app.usuario_id'))::integer")


def da_conta(**opcoes) -> Mapped[int]:
    dona = ForeignKey("usuario.id", ondelete="CASCADE")
    return mapped_column(dona, server_default=CONTA_ATUAL, autoincrement=False, **opcoes)


class PorConta:
    """Toda tabela com dados de uma pessoa. As consultas são filtradas em banco.py."""

    usuario_id: Mapped[int] = da_conta()


class Importado(PorConta):
    """Colunas de tudo o que vem do Garmin ou dos dados fictícios."""

    origem: Mapped[str]
    # Nomes das colunas calculadas pelo painel. As outras foram recebidas da origem.
    calculados: Mapped[list[str]] = mapped_column(ARRAY(String), server_default="{}")


class Atividade(Importado, Base):
    __tablename__ = "atividades"
    __table_args__ = (
        UniqueConstraint("usuario_id", "origem", "id_origem", name="uq_atividades_origem"),
        # Para voltas e marcas só poderem ser da mesma conta que a atividade
        UniqueConstraint("usuario_id", "id", name="uq_atividades_conta"),
        CheckConstraint("modalidade IN ('corrida', 'pedal')", name="ck_atividades_modalidade"),
        CheckConstraint("cardinality(zonas_s) = 5", name="ck_atividades_cinco_zonas"),
        CheckConstraint(
            "(modalidade = 'corrida' AND tipo_manual IN ('longao', 'rodagem_leve', 'intervalado'))"
            " OR (modalidade = 'pedal' AND tipo_manual IN ('pedal_longo', 'pedal_resistencia'))"
            " OR tipo_manual IS NULL",
            name="ck_atividades_tipo_manual",
        ),
        CheckConstraint(
            "(inicio IS NULL) = (desvio_utc_min IS NULL)", name="ck_atividades_inicio_com_desvio"
        ),
        dia_confere("inicio", "data_local", "ck_atividades_data_local"),
        Index("ix_atividades_data", "usuario_id", "data_local", "id"),
        Index("ix_atividades_modalidade_data", "usuario_id", "modalidade", "data_local"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    id_origem: Mapped[str]
    inicio: Mapped[Instante | None]
    # Minutos a somar ao UTC para chegar ao relógio do lugar do treino. São Paulo: -180
    desvio_utc_min: Mapped[int | None]
    # Dia no lugar do treino. Não muda com o FUSO_HORARIO.
    data_local: Mapped[date]
    modalidade: Mapped[str]
    nome: Mapped[str]
    # Vazia em esteira ou rolo sem sensor
    distancia_m: Mapped[int | None]
    duracao_s: Mapped[int]
    fc_media: Mapped[int | None]
    carga: Mapped[float | None]
    potencia_media: Mapped[int | None]
    # Segundos em Z1 a Z5
    zonas_s: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
    # Corrida: segundos por km. Pedal: watts. Um valor a cada trecho_m metros.
    trecho_m: Mapped[int | None]
    trechos: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
    # [[latitude, longitude], ...] em graus, do começo ao fim. Vazio sem GPS.
    # Só é lido quando alguém pede, para não pesar nas listas.
    percurso: Mapped[list[list[float]] | None] = mapped_column(JSONB(none_as_null=True), deferred=True)
    # As medidas do resumo do relógio, só as que existem. Os nomes estão em garmin/metricas.py.
    metricas: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), deferred=True)
    # {"passo_s": 45, "fc": [...], ...}: a média de cada intervalo, sem contar as pausas
    serie: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), deferred=True)
    # Queda do rendimento por batimento entre as metades do treino, em %
    deriva_pct: Mapped[float | None]
    # Tipo de treino escolhido pela pessoa. A sincronização nunca mexe aqui.
    tipo_manual: Mapped[str | None]
    # Quando o arquivo do relógio foi lido. Vazio: ainda falta buscar.
    arquivo_lido_em: Mapped[Instante | None]
    # Quantas vezes a leitura falhou. As que falham vão para o fim da fila.
    arquivo_tentativas: Mapped[int] = mapped_column(server_default="0")


class Volta(PorConta, Base):
    """Voltas marcadas no relógio. Saem junto com a atividade."""

    __tablename__ = "voltas"
    __table_args__ = (
        ForeignKeyConstraint(
            ["usuario_id", "atividade_id"],
            ["atividades.usuario_id", "atividades.id"],
            name="fk_voltas_atividade",
            ondelete="CASCADE",
        ),
        Index("ix_voltas_conta", "usuario_id", "atividade_id"),
    )

    # A conta vem da atividade, pela chave composta.
    usuario_id: Mapped[int] = mapped_column(server_default=CONTA_ATUAL)
    atividade_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    numero: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    distancia_m: Mapped[int]
    duracao_s: Mapped[int]
    fc_media: Mapped[int | None]
    potencia_media: Mapped[int | None]
    fc_maxima: Mapped[int | None]
    # Corrida: passos por minuto. Pedal: rotações por minuto.
    cadencia_media: Mapped[int | None]
    subida_m: Mapped[int | None]


class Marca(PorConta, Base):
    """Melhor trecho de cada atividade, sempre calculado pelo painel. Sai junto com a atividade."""

    __tablename__ = "melhores_marcas"
    __table_args__ = (
        ForeignKeyConstraint(
            ["usuario_id", "atividade_id"],
            ["atividades.usuario_id", "atividades.id"],
            name="fk_melhores_marcas_atividade",
            ondelete="CASCADE",
        ),
        CheckConstraint("medida IN ('tempo', 'potencia')", name="ck_melhores_marcas_medida"),
        Index("ix_melhores_marcas_medida", "usuario_id", "medida", "referencia", "valor"),
        Index("ix_melhores_marcas_conta", "usuario_id", "atividade_id"),
    )

    # A conta vem da atividade, pela chave composta.
    usuario_id: Mapped[int] = mapped_column(server_default=CONTA_ATUAL)
    atividade_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    # tempo: segundos para percorrer a referência em metros.
    # potencia: watts médios durante a referência em segundos.
    medida: Mapped[str] = mapped_column(primary_key=True)
    referencia: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    valor: Mapped[int]


class Noite(Importado, Base):
    """Sono, na data em que a pessoa acordou."""

    __tablename__ = "noites"
    __table_args__ = (
        CheckConstraint(
            "(inicio IS NULL AND fim IS NULL) = (desvio_utc_min IS NULL)", name="ck_noites_horario_com_desvio"
        ),
        dia_confere("fim", "data", "ck_noites_data_em_que_acordou"),
    )

    usuario_id: Mapped[int] = da_conta(primary_key=True)
    data: Mapped[date] = mapped_column(primary_key=True)
    duracao_s: Mapped[int | None]
    pontuacao: Mapped[int | None]
    inicio: Mapped[Instante | None]
    fim: Mapped[Instante | None]
    # No lugar em que a pessoa acordou
    desvio_utc_min: Mapped[int | None]
    # [{"fase": "leve", "segundos": 1320}, ...] na ordem da noite.
    # Com "total": true, é a soma da fase na noite toda, sem ordem. É o que o Garmin entrega.
    fases: Mapped[list[dict] | None] = mapped_column(JSONB(none_as_null=True))


class Hrv(Importado, Base):
    __tablename__ = "hrv"

    usuario_id: Mapped[int] = da_conta(primary_key=True)
    data: Mapped[date] = mapped_column(primary_key=True)
    media_ms: Mapped[int | None]
    faixa_min: Mapped[int | None]
    faixa_max: Mapped[int | None]


class ResumoDiario(Importado, Base):
    __tablename__ = "resumos_diarios"

    usuario_id: Mapped[int] = da_conta(primary_key=True)
    data: Mapped[date] = mapped_column(primary_key=True)
    fc_repouso: Mapped[int | None]
    body_battery_ao_acordar: Mapped[int | None]


class Mes(Importado, Base):
    """Indicadores mensais, no primeiro dia do mês."""

    __tablename__ = "meses"

    usuario_id: Mapped[int] = da_conta(primary_key=True)
    mes: Mapped[date] = mapped_column(primary_key=True)
    vo2_corrida: Mapped[float | None]
    vo2_pedal: Mapped[float | None]
    ritmo_leve_s_km: Mapped[int | None]
    potencia_20min: Mapped[int | None]


class Prova(PorConta, Base):
    """Cadastrada pela pessoa. Não existe no Garmin."""

    __tablename__ = "provas"
    __table_args__ = (
        CheckConstraint("distancia_m > 0 AND tempo_desejado_s > 0", name="ck_provas_valores_positivos"),
        Index("ix_provas_conta", "usuario_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str]
    data: Mapped[date]
    distancia_m: Mapped[int]
    tempo_desejado_s: Mapped[int]


class Meta(PorConta, Base):
    """Meta anual cadastrada pela pessoa. Não existe no Garmin."""

    __tablename__ = "metas"
    __table_args__ = (
        UniqueConstraint("usuario_id", "ano", "medida", name="uq_metas_ano_medida"),
        CheckConstraint(
            "medida IN ('distancia_corrida', 'distancia_pedal', 'noites_de_sono')", name="ck_metas_medida"
        ),
        CheckConstraint("alvo > 0", name="ck_metas_alvo_positivo"),
        CheckConstraint(
            "(medida = 'noites_de_sono') = (sono_minimo_s IS NOT NULL)", name="ck_metas_sono_minimo"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ano: Mapped[int]
    medida: Mapped[str]
    # Metros nas metas de distância, noites na meta de sono
    alvo: Mapped[int]
    sono_minimo_s: Mapped[int | None]


class TreinoPlanejado(PorConta, Base):
    """Um treino da planilha da pessoa. Não existe no Garmin."""

    __tablename__ = "treinos_planejados"
    __table_args__ = (
        CheckConstraint("modalidade IN ('corrida', 'pedal')", name="ck_treinos_planejados_modalidade"),
        CheckConstraint("distancia_m > 0 AND duracao_s > 0", name="ck_treinos_planejados_positivos"),
        Index("ix_treinos_planejados_data", "usuario_id", "data", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    data: Mapped[date]
    modalidade: Mapped[str]
    nome: Mapped[str]
    # Vazias quando a pessoa não planejou por distância ou por tempo
    distancia_m: Mapped[int | None]
    duracao_s: Mapped[int | None]
    observacoes: Mapped[str | None]


class ConexaoGarmin(PorConta, Base):
    """A chave pessoal de cada conta, só cifrada."""

    __tablename__ = "conexao_garmin"

    usuario_id: Mapped[int] = da_conta(primary_key=True)
    chave_cifrada: Mapped[bytes]
    vence_em: Mapped[date]
    cadastrada_em: Mapped[Instante] = mapped_column(server_default=func.now())
    # Vazio enquanto o Garmin aceitar a chave
    recusada_em: Mapped[Instante | None]
    # A pessoa pediu para sincronizar agora. Fica vazio quando a sincronização começa.
    pedida_em: Mapped[Instante | None]


class Sincronizacao(PorConta, Base):
    """Uma execução da sincronização. Sem resultado, ela ainda está em andamento."""

    __tablename__ = "sincronizacoes"
    __table_args__ = (
        CheckConstraint("resultado IN ('sucesso', 'parcial', 'falha')", name="ck_sincronizacoes_resultado"),
        CheckConstraint("(terminada_em IS NULL) = (resultado IS NULL)", name="ck_sincronizacoes_fim"),
        Index("ix_sincronizacoes_iniciada_em", "usuario_id", "iniciada_em"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    iniciada_em: Mapped[Instante] = mapped_column(server_default=func.now())
    terminada_em: Mapped[Instante | None]
    resultado: Mapped[str | None]
    itens: Mapped[int] = mapped_column(server_default="0")
    # O que deu errado, em linguagem simples e sem dados pessoais
    mensagem: Mapped[str | None]


class Progresso(PorConta, Base):
    """Dias já consultados no Garmin, por tipo de dado. É daqui que a carga inicial continua."""

    __tablename__ = "progresso_da_sincronizacao"
    __table_args__ = (CheckConstraint("de <= ate", name="ck_progresso_periodo"),)

    usuario_id: Mapped[int] = da_conta(primary_key=True)
    tipo: Mapped[str] = mapped_column(primary_key=True)
    de: Mapped[date]
    ate: Mapped[date]
    # Quantas sincronizações seguidas ouviram um não do Garmin para os dias antes de "de"
    recusas: Mapped[int] = mapped_column(server_default="0")


class Usuario(Base):
    """Uma conta. Tudo o que é da pessoa sai junto com ela.

    Entra só com o Google ou só com senha, nunca com os dois. A senha é das contas criadas antes da
    entrada com o Google e das que perderam o acesso a ele (redefinir_senha.py).
    """

    __tablename__ = "usuario"
    __table_args__ = (
        UniqueConstraint("nome", name="uq_usuario_nome"),
        UniqueConstraint("google_sub", name="uq_usuario_google_sub"),
        CheckConstraint(
            "num_nonnulls(nome, senha_hash) = CASE WHEN google_sub IS NULL THEN 2 ELSE 0 END",
            name="ck_usuario_google_ou_senha",
        ),
        CheckConstraint("sexo IN ('feminino', 'masculino', 'outro')", name="ck_usuario_sexo"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Identificador da conta Google. O e-mail pode mudar de dono, este não.
    google_sub: Mapped[str | None]
    nome: Mapped[str | None]
    senha_hash: Mapped[str | None]
    # O da última entrada com o Google. Serve para o administrador reconhecer a conta, nunca para entrar.
    email: Mapped[str | None]
    # Informado pela própria pessoa, para as cores do painel. Vazio: não informou, ou prefere não dizer.
    sexo: Mapped[str | None]
    # Quem instalou o painel. Só a criação da conta preenche, e o banco recusa mudar depois pela API.
    admin: Mapped[bool] = mapped_column(server_default=false())
    # O administrador suspendeu o acesso. Os dados continuam guardados.
    suspensa_em: Mapped[Instante | None]
    ultima_entrada_em: Mapped[Instante | None]
    criado_em: Mapped[Instante] = mapped_column(server_default=func.now())


class Assinatura(Base):
    """O plano de uma conta. Sem linha, a conta não tem plano. Vencida é calculada, não gravada.

    Não é PorConta: o painel administrativo e a cobrança a leem sem identificar a conta. Depois de
    identificada, a conta só lê a própria linha, pela regra do PostgreSQL.
    """

    __tablename__ = "assinaturas"
    __table_args__ = (
        CheckConstraint(
            "plano IN ('teste', 'um_esporte', 'dois_esportes', 'dois_esportes_anual')",
            name="ck_assinaturas_plano",
        ),
        CheckConstraint("modalidade IN ('corrida', 'pedal')", name="ck_assinaturas_modalidade"),
        CheckConstraint(
            "(plano = 'um_esporte') = (modalidade IS NOT NULL)", name="ck_assinaturas_um_esporte"
        ),
        CheckConstraint("situacao IN ('ativa', 'pendente', 'cancelada')", name="ck_assinaturas_situacao"),
    )

    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id", ondelete="CASCADE"), primary_key=True, autoincrement=False
    )
    plano: Mapped[str]
    # Só no plano de um esporte
    modalidade: Mapped[str | None]
    # Pendente: falta o pagamento
    situacao: Mapped[str] = mapped_column(server_default="ativa")
    # Último dia de uso, incluído. Vazia: sem prazo
    valida_ate: Mapped[date | None]
    criada_em: Mapped[Instante] = mapped_column(server_default=func.now())
    atualizada_em: Mapped[Instante] = mapped_column(server_default=func.now())


class AcaoDaAdministracao(Base):
    """O que o administrador fez em uma conta. Sai junto com ela."""

    __tablename__ = "acoes_da_administracao"
    __table_args__ = (
        CheckConstraint("acao IN ('plano', 'suspensao', 'reativacao')", name="ck_acoes_acao"),
        Index("ix_acoes_cliente", "cliente_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"))
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    em: Mapped[Instante] = mapped_column(server_default=func.now())
    acao: Mapped[str]
    detalhe: Mapped[str | None]


class Pagamento(PorConta, Base):
    """Uma cobrança criada no Mercado Pago. Nada do cartão nem de quem pagou é guardado."""

    __tablename__ = "pagamentos"
    __table_args__ = (
        UniqueConstraint("ordem", name="uq_pagamentos_ordem"),
        CheckConstraint(
            "plano IN ('um_esporte', 'dois_esportes', 'dois_esportes_anual')", name="ck_pagamentos_plano"
        ),
        CheckConstraint(
            "CASE WHEN plano = 'um_esporte' THEN coalesce(modalidade IN ('corrida', 'pedal'), false)"
            " ELSE modalidade IS NULL END",
            name="ck_pagamentos_modalidade",
        ),
        CheckConstraint("centavos > 0", name="ck_pagamentos_valor"),
        CheckConstraint(
            "situacao IN ('pendente', 'pago', 'cancelado', 'estornado')", name="ck_pagamentos_situacao"
        ),
        CheckConstraint(
            "num_nonnulls(pago_em, vale_de, vale_ate) IN (0, 3)"
            " AND (situacao <> 'pago' OR pago_em IS NOT NULL)",
            name="ck_pagamentos_periodo",
        ),
        Index("ix_pagamentos_conta", "usuario_id", "criado_em"),
    )

    # Criada pelo painel e enviada ao Mercado Pago, que a devolve nas consultas
    referencia: Mapped[str] = mapped_column(primary_key=True)
    plano: Mapped[str]
    modalidade: Mapped[str | None]
    # O preço no dia da compra
    centavos: Mapped[int]
    situacao: Mapped[str] = mapped_column(server_default="pendente")
    # Número da ordem no Mercado Pago e página em que a pessoa paga
    ordem: Mapped[str]
    endereco: Mapped[str]
    criado_em: Mapped[Instante] = mapped_column(server_default=func.now())
    pago_em: Mapped[Instante | None]
    # Primeiro e último dia que este pagamento cobre
    vale_de: Mapped[date | None]
    vale_ate: Mapped[date | None]
    # O plano que estava valendo quando este foi pago. Volta se este for devolvido.
    plano_antes: Mapped[str | None]
    modalidade_antes: Mapped[str | None]


class SessaoDeAcesso(Base):
    """Guarda só o resumo do token. Uma cópia do banco não permite entrar no painel."""

    __tablename__ = "sessoes"

    token_hash: Mapped[str] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    criada_em: Mapped[Instante] = mapped_column(server_default=func.now())
    expira_em: Mapped[Instante] = mapped_column(index=True)


class TentativaDeEntrada(Base):
    """Uma entrada sem sucesso. Do nome digitado fica só um resumo."""

    __tablename__ = "tentativas_de_entrada"

    id: Mapped[int] = mapped_column(primary_key=True)
    em: Mapped[Instante]
    nome_hash: Mapped[str]
