"""Situação da sincronização e o pedido de "sincronizar agora". Quem busca os dados é outro processo."""

from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from . import cofre
from .banco import Sessao, conta_atual
from .chave import chave_salva
from .chave import conexao as conexao_atual
from .config import config
from .modelos import ConexaoGarmin, Progresso, Sincronizacao

# Quem sincroniza uma conta segura a trava (TRAVA, conta) no banco. Ela se solta sozinha se o processo cair.
TRAVA = 604
INTERROMPIDA = "a sincronização foi interrompida e vai continuar de onde parou"
PARADA = "o processo que busca os dados no Garmin não está rodando. Reinicie o painel"
# O processo confere os pedidos a cada poucos segundos.
ESPERA_MAXIMA = timedelta(minutes=2)

Estado = Literal["desconectado", "aguardando", "em_andamento", "sucesso", "parcial", "falha"]


class SituacaoDaSincronizacao(BaseModel):
    estado: Estado
    # Do último resultado sem falhas, no FUSO_HORARIO
    ultimo_sucesso_dia: date | None
    ultimo_sucesso_hora: str | None
    mensagem: str | None
    # O histórico já buscado vai deste dia até hoje
    historico_desde: date | None


def em_andamento(s: Session) -> bool:
    consulta = """SELECT EXISTS (SELECT FROM pg_locks WHERE locktype = 'advisory' AND granted
        AND database = (SELECT oid FROM pg_database WHERE datname = current_database())
        AND classid = :trava AND objid = :conta AND objsubid = 2)"""
    return bool(s.scalar(text(consulta), {"trava": TRAVA, "conta": conta_atual(s)}))


def pedida_desde(conexao: ConexaoGarmin, ultima: Sincronizacao | None) -> datetime | None:
    """Desde quando há uma sincronização para começar: a pessoa pediu ou acabou de salvar a chave."""
    if conexao.pedida_em:
        return conexao.pedida_em
    chave_nova = ultima is None or ultima.iniciada_em < conexao.cadastrada_em
    return conexao.cadastrada_em if chave_nova and conexao.recusada_em is None else None


def estado_atual(s: Session, ultima: Sincronizacao | None) -> tuple[Estado, str | None]:
    conexao = conexao_atual(s)
    if conexao is None:
        return "desconectado", None
    if ultima and ultima.resultado is None:
        return ("em_andamento", None) if em_andamento(s) else ("falha", INTERROMPIDA)
    try:
        chave_salva(s)
    except cofre.CofreFechado as erro:
        return "falha", str(erro)
    desde = pedida_desde(conexao, ultima)
    if desde:
        parada = datetime.now(UTC) - desde > ESPERA_MAXIMA
        return ("falha", PARADA) if parada else ("aguardando", None)
    return (ultima.resultado, ultima.mensagem) if ultima else ("falha", None)


def situacao(s: Session) -> SituacaoDaSincronizacao:
    ultima = s.scalar(select(Sincronizacao).order_by(Sincronizacao.iniciada_em.desc()).limit(1))
    com_sucesso = Sincronizacao.resultado == "sucesso"
    sucesso = s.scalar(select(func.max(Sincronizacao.terminada_em)).where(com_sucesso))
    local = sucesso and sucesso.astimezone(config.fuso_horario)
    estado, mensagem = estado_atual(s, ultima)
    return SituacaoDaSincronizacao(
        estado=estado,
        ultimo_sucesso_dia=local.date() if local else None,
        ultimo_sucesso_hora=f"{local:%H:%M}" if local else None,
        mensagem=mensagem,
        historico_desde=s.scalar(select(func.max(Progresso.de))),
    )


rotas = APIRouter(prefix="/api/sincronizacao", tags=["garmin"])


@rotas.get("")
def ver_sincronizacao(s: Sessao) -> SituacaoDaSincronizacao:
    return situacao(s)


@rotas.post("")
def sincronizar_agora(s: Sessao) -> SituacaoDaSincronizacao:
    try:
        if chave_salva(s) is None:
            raise HTTPException(409, "Conecte o Garmin antes de sincronizar")
    except cofre.CofreFechado as erro:
        raise HTTPException(409, f"{erro}") from None
    if situacao(s).estado != "em_andamento":
        conexao_atual(s).pedida_em = datetime.now(UTC)
        s.commit()
    return situacao(s)
