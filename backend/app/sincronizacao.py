"""Situação da sincronização e o pedido de "sincronizar agora". Quem busca os dados é outro processo."""

from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from . import cofre
from .banco import Sessao
from .chave import chave_salva
from .config import config
from .modelos import ConexaoGarmin, Progresso, Sincronizacao

# Quem sincroniza segura esta trava no banco. Ela se solta sozinha se o processo cair.
TRAVA = 604
INTERROMPIDA = "a sincronização foi interrompida e vai continuar de onde parou"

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
        AND classid = 0 AND objid = :trava AND objsubid = 1)"""
    return bool(s.scalar(text(consulta), {"trava": TRAVA}))


def situacao(s: Session) -> SituacaoDaSincronizacao:
    conexao = s.get(ConexaoGarmin, 1)
    ultima = s.scalar(select(Sincronizacao).order_by(Sincronizacao.iniciada_em.desc()).limit(1))
    sucesso = s.scalar(
        select(func.max(Sincronizacao.terminada_em)).where(Sincronizacao.resultado == "sucesso")
    )
    local = sucesso and sucesso.astimezone(config.fuso_horario)
    mensagem = ultima.mensagem if ultima else None
    if conexao is None:
        estado = "desconectado"
    elif ultima and ultima.resultado is None:
        # A trava aparece um instante antes do registro e some um instante depois.
        rodando = em_andamento(s)
        estado, mensagem = ("em_andamento", None) if rodando else ("falha", INTERROMPIDA)
    elif conexao.pedida_em or (conexao.recusada_em is None and ultima is None):
        estado = "aguardando"
    else:
        estado = ultima.resultado if ultima else "falha"
    return SituacaoDaSincronizacao(
        estado=estado,
        ultimo_sucesso_dia=local.date() if local else None,
        ultimo_sucesso_hora=f"{local:%H:%M}" if local else None,
        mensagem=mensagem if estado in ("parcial", "falha") else None,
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
        s.get(ConexaoGarmin, 1).pedida_em = datetime.now(UTC)
        s.commit()
    return situacao(s)
