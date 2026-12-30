"""Pagamento das assinaturas, por Pix ou cartão. Cada pagamento vale por um período e não se renova sozinho.

A situação de um pagamento vem sempre da API do Mercado Pago. O aviso dele e a volta da pessoa ao painel
só dizem que está na hora de consultar.
"""

import uuid
from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from . import conta, datas, mercado_pago
from .banco import Sessao, conta_atual, identificar
from .config import config
from .esquemas import Modalidade
from .modelos import Assinatura, Pagamento

Plano = Literal["um_esporte", "dois_esportes", "dois_esportes_anual"]

# Preço em centavos, meses e nome na página de pagamento. A página de entrada repete os preços em
# frontend/lib/planos.ts, e um teste confere se são iguais.
PLANOS: dict[str, tuple[int, int, str]] = {
    "um_esporte": (1990, 1, "Um esporte, 1 mês"),
    "dois_esportes": (2490, 1, "Dois esportes, 1 mês"),
    "dois_esportes_anual": (19990, 12, "Dois esportes, 1 ano"),
}
# O endereço de pagamento vale 24 horas. Perto do fim, é melhor criar outro.
REAPROVEITAR_POR = timedelta(hours=20)
# Cada consulta pode demorar. Os pendentes mais antigos ficam para o aviso.
CONFERIR_NO_MAXIMO = 3
MOSTRAR_NO_MAXIMO = 24

DESLIGADA = HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "A cobrança não está ligada neste painel")
FORA_DO_AR = HTTPException(status.HTTP_502_BAD_GATEWAY, "O Mercado Pago não respondeu")

rotas = APIRouter(prefix="/api", tags=["assinatura"], dependencies=[Depends(conta.exigir_token)])
# Chamada pelo Mercado Pago, que não tem sessão. A assinatura do aviso faz o papel dela.
rotas_do_aviso = APIRouter(prefix="/api/pagamentos", tags=["assinatura"])


class Pedido(BaseModel):
    plano: Plano
    modalidade: Modalidade | None = None

    @model_validator(mode="after")
    def conferir_modalidade(self):
        if (self.plano == "um_esporte") != (self.modalidade is not None):
            raise ValueError("A modalidade vale só para o plano de um esporte")
        return self


class Endereco(BaseModel):
    endereco: str


class PagamentoFeito(BaseModel):
    plano: Plano
    modalidade: Modalidade | None
    centavos: int
    situacao: Literal["pendente", "pago", "cancelado", "estornado"]
    dia: date
    vale_ate: date | None
    # Só enquanto ainda dá para pagar
    endereco: str | None


class SituacaoDaAssinatura(BaseModel):
    cobranca: bool
    # Vazio em uma conta sem assinatura
    plano: Literal["teste", "um_esporte", "dois_esportes", "dois_esportes_anual"] | None
    modalidade: Modalidade | None
    ativa: bool
    # Último dia de uso. Vazio: sem prazo.
    valida_ate: date | None
    pagamentos: list[PagamentoFeito]


class Aviso(BaseModel):
    ordem: str = Field(min_length=1, max_length=100)
    assinatura: str = Field(max_length=500)
    pedido: str = Field(max_length=200)


def fim_do_periodo(inicio: date, meses: int) -> date:
    """Último dia. De 31 de janeiro, um mês vai até o fim de fevereiro."""
    mes = inicio.month - 1 + meses
    ano, mes = inicio.year + mes // 12, mes % 12 + 1
    ultimo = monthrange(ano, mes)[1]
    if inicio.day > ultimo:
        return date(ano, mes, ultimo)
    return date(ano, mes, inicio.day) - timedelta(days=1)


def ler_assinatura(s: Session, usuario_id: int):
    # Pela tabela, e não pela classe: o aviso lê sem conta identificada.
    t = Assinatura.__table__
    return s.execute(select(t).where(t.c.usuario_id == usuario_id)).one_or_none()


def travar_assinatura(s: Session, usuario_id: int):
    """O administrador também pode estar mudando o plano agora. Dentro da conta, o banco só deixa ler."""
    s.flush()
    identificar(s, None)
    t = Assinatura.__table__
    a = s.execute(select(t).where(t.c.usuario_id == usuario_id).with_for_update()).one_or_none()
    identificar(s, usuario_id)
    return a


def em_dia(a) -> bool:
    return a is not None and a.situacao == "ativa" and (a.valida_ate is None or a.valida_ate >= datas.hoje())


@rotas.get("/assinatura")
def situacao(s: Sessao) -> SituacaoDaAssinatura:
    a = ler_assinatura(s, conta_atual(s))
    recentes = s.scalars(select(Pagamento).order_by(Pagamento.criado_em.desc()).limit(MOSTRAR_NO_MAXIMO))
    limite = datetime.now(UTC) - timedelta(days=1)
    return SituacaoDaAssinatura(
        cobranca=config.cobranca_ligada,
        plano=a.plano if a else None,
        modalidade=a.modalidade if a else None,
        ativa=em_dia(a),
        valida_ate=a.valida_ate if a else None,
        pagamentos=[
            PagamentoFeito(
                plano=p.plano,
                modalidade=p.modalidade,
                centavos=p.centavos,
                situacao=p.situacao,
                dia=datas.dia_local(p.pago_em or p.criado_em),
                vale_ate=p.vale_ate,
                endereco=p.endereco if p.situacao == "pendente" and p.criado_em > limite else None,
            )
            for p in recentes
        ],
    )


@rotas.post("/pagamentos", status_code=status.HTTP_201_CREATED)
def comecar(s: Sessao, pedido: Pedido) -> Endereco:
    """Cria a cobrança e devolve a página do Mercado Pago em que a pessoa paga."""
    if not config.cobranca_ligada:
        raise DESLIGADA
    a = ler_assinatura(s, conta_atual(s))
    if em_dia(a):
        if a.valida_ate is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Sua assinatura não tem prazo para acabar")
        if pedido.plano == "um_esporte" and a.plano.startswith("dois_esportes"):
            # Os dias já pagos com dois esportes seriam perdidos.
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Para mudar para um esporte, espere o plano atual terminar"
            )
    centavos, _, titulo = PLANOS[pedido.plano]
    # Quem desistiu no meio volta para a mesma cobrança, e não corre o risco de pagar duas vezes.
    aberto = s.scalar(
        select(Pagamento.endereco)
        .where(
            Pagamento.situacao == "pendente",
            Pagamento.plano == pedido.plano,
            Pagamento.modalidade.is_not_distinct_from(pedido.modalidade),
            Pagamento.centavos == centavos,
            Pagamento.criado_em > datetime.now(UTC) - REAPROVEITAR_POR,
        )
        .order_by(Pagamento.criado_em.desc())
        .limit(1)
    )
    if aberto:
        return Endereco(endereco=aberto)
    # Solta a conexão com o banco enquanto espera o Mercado Pago.
    s.commit()
    referencia = uuid.uuid4().hex
    try:
        ordem, endereco = mercado_pago.criar_ordem(referencia, titulo, centavos)
    except mercado_pago.SemResposta:
        raise FORA_DO_AR from None
    s.add(
        Pagamento(
            referencia=referencia,
            plano=pedido.plano,
            modalidade=pedido.modalidade,
            centavos=centavos,
            ordem=ordem,
            endereco=endereco,
        )
    )
    s.commit()
    return Endereco(endereco=endereco)


@rotas.post("/pagamentos/conferir", status_code=status.HTTP_204_NO_CONTENT)
def conferir_pendentes(s: Sessao) -> Response:
    """Para a volta ao painel: funciona também onde o aviso do Mercado Pago não chega."""
    if not config.cobranca_ligada:
        raise DESLIGADA
    ordens = s.scalars(
        select(Pagamento.ordem)
        .where(Pagamento.situacao == "pendente")
        .order_by(Pagamento.criado_em.desc())
        .limit(CONFERIR_NO_MAXIMO)
    ).all()
    eu = conta_atual(s)
    s.commit()
    try:
        for ordem in ordens:
            atualizar(s, eu, ordem)
    except mercado_pago.SemResposta:
        raise FORA_DO_AR from None
    return Response(status_code=204)


@rotas_do_aviso.post("/avisos", status_code=status.HTTP_204_NO_CONTENT)
def receber_aviso(s: Sessao, aviso: Aviso) -> Response:
    """O aviso só diz qual ordem mudou. O que mudou é perguntado ao Mercado Pago."""
    if not config.cobranca_ligada or not config.mercado_pago_assinatura_secreta.get_secret_value():
        raise DESLIGADA
    if not mercado_pago.aviso_e_verdadeiro(aviso.assinatura, aviso.ordem, aviso.pedido):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Aviso sem assinatura válida")
    t = Pagamento.__table__
    dona = s.scalar(select(t.c.usuario_id).where(t.c.ordem == aviso.ordem))
    s.commit()
    # Uma ordem desconhecida é de outro sistema da mesma conta, ou de alguém que apagou a conta do painel.
    if dona is not None:
        try:
            atualizar(s, dona, aviso.ordem)
        except mercado_pago.SemResposta:
            # Sem um 200, o Mercado Pago avisa de novo mais tarde.
            raise FORA_DO_AR from None
    return Response(status_code=204)


def atualizar(s: Session, usuario_id: int, ordem: str) -> None:
    """Consulta a ordem e aplica a mudança uma única vez, mesmo com dois avisos ao mesmo tempo."""
    lida = mercado_pago.ler_ordem(ordem)
    identificar(s, usuario_id)
    # Um pagamento por vez em cada conta: dois períodos comprados juntos precisam se somar.
    s.execute(select(func.pg_advisory_xact_lock(func.hashtext("pagamentos"), usuario_id)))
    p = s.scalar(select(Pagamento).where(Pagamento.ordem == ordem).execution_options(populate_existing=True))
    if p is not None:
        if (lida.referencia, lida.centavos) != (p.referencia, p.centavos):
            mercado_pago.registro.error("Uma ordem do Mercado Pago não combina com o pagamento guardado")
        elif lida.situacao == "pago" and p.situacao in ("pendente", "cancelado"):
            pagar(s, p)
        elif lida.situacao == "estornado" and p.situacao != "estornado":
            estornar(s, p)
        elif lida.situacao == "cancelado" and p.situacao == "pendente":
            p.situacao = "cancelado"
    s.commit()


def pagar(s: Session, p: Pagamento) -> None:
    a = travar_assinatura(s, p.usuario_id)
    # Pagar antes do fim não perde os dias que faltam.
    comeco = a.valida_ate + timedelta(days=1) if em_dia(a) and a.valida_ate else datas.hoje()
    p.situacao, p.pago_em = "pago", datetime.now(UTC)
    p.vale_de, p.vale_ate = comeco, fim_do_periodo(comeco, PLANOS[p.plano][1])
    # Liberada pelo dono sem prazo depois de a cobrança começar: o pagamento não encurta isso.
    sem_prazo = em_dia(a) and a.valida_ate is None
    gravar_assinatura(s, p.usuario_id, p.plano, p.modalidade, "ativa", None if sem_prazo else p.vale_ate)


def estornar(s: Session, p: Pagamento) -> None:
    valia = p.situacao == "pago"
    p.situacao = "estornado"
    a = travar_assinatura(s, p.usuario_id)
    if not valia or a is None or a.valida_ate is None:
        return
    outro = s.scalar(
        select(Pagamento)
        .where(Pagamento.situacao == "pago", Pagamento.vale_ate >= datas.hoje())
        .order_by(Pagamento.vale_ate.desc())
        .limit(1)
    )
    if outro is None:
        gravar_assinatura(s, p.usuario_id, a.plano, a.modalidade, "cancelada", a.valida_ate)
        return
    # Resta outro período pago. Saem só os dias do que foi devolvido.
    if outro.vale_ate > p.vale_ate:
        dias = p.vale_ate - max(p.vale_de, datas.hoje()) + timedelta(days=1)
        if dias > timedelta(0):
            outro.vale_de, outro.vale_ate = outro.vale_de - dias, outro.vale_ate - dias
    gravar_assinatura(s, p.usuario_id, outro.plano, outro.modalidade, a.situacao, outro.vale_ate)


def gravar_assinatura(
    s: Session, usuario_id: int, plano: str, modalidade: str | None, nova: str, valida_ate: date | None
) -> None:
    """Quem grava é a API, sem conta identificada."""
    s.flush()
    identificar(s, None)
    valores = {"plano": plano, "modalidade": modalidade, "situacao": nova, "valida_ate": valida_ate}
    s.execute(
        insert(Assinatura.__table__)
        .values(usuario_id=usuario_id, **valores)
        .on_conflict_do_update(index_elements=["usuario_id"], set_=valores | {"atualizada_em": func.now()})
    )
    identificar(s, usuario_id)
