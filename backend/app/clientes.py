"""Painel administrativo: quem são os clientes, o plano de cada um e a suspensão do acesso.

Só alcança a conta e a assinatura. Treinos, sono e a chave do Garmin de um cliente ficam fora daqui: o
usuário da API no banco não os enxerga sem identificar a conta, e nenhuma rota deste módulo faz isso.
"""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, StringConstraints
from sqlalchemy import Select, String, case, cast, delete, func, or_, select, update
from sqlalchemy.orm import Session

from . import datas
from .banco import Sessao
from .conta import TextoValido, exigir_admin
from .esquemas import Modalidade
from .modelos import AcaoDaAdministracao, Assinatura, SessaoDeAcesso, Usuario
from .rotas import Id

DIAS_DE_TESTE = 7
POR_PAGINA = 25

Plano = Literal["teste", "um_esporte", "dois_esportes", "dois_esportes_anual"]
Situacao = Literal["ativa", "pendente", "cancelada"]
Estado = Literal["ativo", "teste", "pendente", "vencido", "cancelado", "suspenso", "sem_plano"]

NOME_DO_PLANO = {
    "teste": "Teste grátis",
    "um_esporte": "Um esporte",
    "dois_esportes": "Dois esportes",
    "dois_esportes_anual": "Dois esportes, anual",
}


class Cliente(BaseModel):
    id: int
    # Vazio até a primeira entrada com o Google depois que o painel passou a guardar o e-mail
    email: str | None
    admin: bool
    estado: Estado
    plano: Plano | None
    modalidade: Modalidade | None
    situacao: Situacao | None
    # Último dia de uso. Vazia: sem prazo
    valida_ate: date | None
    criado_em: date
    ultima_entrada_em: date | None
    suspensa_em: date | None


class Clientes(BaseModel):
    # Quantas contas há em cada estado, sem contar os filtros
    por_estado: dict[Estado, int]
    # Quantas passaram pelos filtros, em todas as páginas
    total: int
    pagina: int
    paginas: int
    clientes: list[Cliente]


class Acao(BaseModel):
    em: date
    acao: Literal["plano", "suspensao", "reativacao"]
    detalhe: str | None
    # Vazio se a conta de quem fez não existe mais ou não tem e-mail
    por: str | None


class Ficha(BaseModel):
    cliente: Cliente
    # As mais novas primeiro
    acoes: list[Acao]


class NovaAssinatura(BaseModel):
    # Vazio: a conta fica sem plano
    plano: Plano | None
    modalidade: Modalidade | None = None
    situacao: Situacao = "ativa"
    valida_ate: date | None = None


class Suspensao(BaseModel):
    motivo: Annotated[str, StringConstraints(max_length=200, strip_whitespace=True), TextoValido] = ""


Admin = Annotated[int, Depends(exigir_admin)]
rotas = APIRouter(prefix="/api/admin/clientes", tags=["administração"])


def estado_na_consulta():
    """A suspensão vale mais que o plano. O prazo é conferido na hora, sem depender de uma rotina diária."""
    return case(
        (Usuario.suspensa_em.is_not(None), "suspenso"),
        (Assinatura.usuario_id.is_(None), "sem_plano"),
        (Assinatura.situacao == "cancelada", "cancelado"),
        (Assinatura.valida_ate < datas.hoje(), "vencido"),
        (Assinatura.situacao == "pendente", "pendente"),
        (Assinatura.plano == "teste", "teste"),
        else_="ativo",
    )


def consulta_de_clientes() -> Select:
    colunas = (Usuario.id, Usuario.email, Usuario.admin, Usuario.criado_em, Usuario.ultima_entrada_em)
    da_assinatura = (Assinatura.plano, Assinatura.modalidade, Assinatura.situacao, Assinatura.valida_ate)
    return select(
        *colunas, Usuario.suspensa_em, *da_assinatura, estado_na_consulta().label("estado")
    ).outerjoin(Assinatura, Assinatura.usuario_id == Usuario.id)


def montar(linha) -> dict:
    dados = dict(linha._mapping)
    for nome in ("criado_em", "ultima_entrada_em", "suspensa_em"):
        dados[nome] = datas.dia_local(dados[nome]) if dados[nome] else None
    return dados


@rotas.get("")
def listar(
    s: Sessao,
    _: Admin,
    busca: Annotated[str, StringConstraints(max_length=200, strip_whitespace=True), TextoValido] = "",
    estado: Estado | None = None,
    plano: Plano | None = None,
    pagina: Annotated[int, Query(ge=1, le=100_000)] = 1,
) -> Clientes:
    consulta = consulta_de_clientes()
    situacao = estado_na_consulta()
    contagem = select(situacao, func.count()).select_from(Usuario).outerjoin(Assinatura).group_by(situacao)
    por_estado = {estado: contas for estado, contas in s.execute(contagem)}
    if busca:
        pelo_numero = cast(Usuario.id, String) == busca
        consulta = consulta.where(or_(Usuario.email.icontains(busca, autoescape=True), pelo_numero))
    if estado:
        consulta = consulta.where(situacao == estado)
    if plano:
        consulta = consulta.where(Assinatura.plano == plano)
    total = s.scalar(select(func.count()).select_from(consulta.subquery()))
    paginas = max(1, -(-total // POR_PAGINA))
    # Um cliente a menos pode ter acabado com a última página.
    pagina = min(pagina, paginas)
    linhas = s.execute(
        consulta.order_by(Usuario.id.desc()).limit(POR_PAGINA).offset((pagina - 1) * POR_PAGINA)
    )
    return Clientes(
        por_estado=por_estado,
        total=total,
        pagina=pagina,
        paginas=paginas,
        clientes=[montar(x) for x in linhas],
    )


def ficha(s: Session, cliente_id: int) -> Ficha:
    linha = s.execute(consulta_de_clientes().where(Usuario.id == cliente_id)).one_or_none()
    if linha is None:
        raise HTTPException(404, "Cliente não encontrado")
    acoes = s.execute(
        select(AcaoDaAdministracao, Usuario.email)
        .outerjoin(Usuario, Usuario.id == AcaoDaAdministracao.admin_id)
        .where(AcaoDaAdministracao.cliente_id == cliente_id)
        .order_by(AcaoDaAdministracao.id.desc())
        .limit(50)
    )
    return Ficha(
        cliente=montar(linha),
        acoes=[
            Acao(em=datas.dia_local(a.em), acao=a.acao, detalhe=a.detalhe, por=email) for a, email in acoes
        ],
    )


@rotas.get("/{id}")
def ver(s: Sessao, _: Admin, id: Id) -> Ficha:
    return ficha(s, id)


def bloquear(s: Session, cliente_id: int) -> tuple[bool, datetime | None]:
    """Uma mudança por vez em cada conta. Devolve se é administradora e desde quando está suspensa."""
    consulta = select(Usuario.admin, Usuario.suspensa_em).where(Usuario.id == cliente_id)
    linha = s.execute(consulta.with_for_update(key_share=True)).one_or_none()
    if linha is None:
        raise HTTPException(404, "Cliente não encontrado")
    return linha.admin, linha.suspensa_em


def descrever(plano: str, modalidade: str | None, situacao: str, valida_ate: date | None) -> str:
    esporte = f" ({modalidade})" if modalidade else ""
    prazo = f"até {valida_ate:%d/%m/%Y}" if valida_ate else "sem prazo"
    return f"{NOME_DO_PLANO[plano]}{esporte}, {situacao}, {prazo}"


@rotas.put("/{id}/assinatura")
def mudar_assinatura(s: Sessao, admin: Admin, id: Id, nova: NovaAssinatura) -> Ficha:
    if nova.plano == "um_esporte" and nova.modalidade is None:
        raise HTTPException(422, {"modalidade": "Escolha o esporte deste plano"})
    if nova.valida_ate and not 2020 <= nova.valida_ate.year <= 2100:
        raise HTTPException(422, {"valida_ate": "Confira o ano"})
    bloquear(s, id)
    atual = s.get(Assinatura, id, with_for_update=True)
    antes = descrever(atual.plano, atual.modalidade, atual.situacao, atual.valida_ate) if atual else None
    if nova.plano is None:
        depois = None
        if atual:
            s.delete(atual)
    else:
        if atual is None:
            atual = Assinatura(usuario_id=id)
            s.add(atual)
        atual.plano = nova.plano
        # Só o plano de um esporte tem um escolhido.
        atual.modalidade = nova.modalidade if nova.plano == "um_esporte" else None
        atual.situacao, atual.valida_ate = nova.situacao, nova.valida_ate
        depois = descrever(atual.plano, atual.modalidade, atual.situacao, atual.valida_ate)
    if antes != depois:
        if atual is not None and depois is not None:
            atual.atualizada_em = datetime.now(UTC)
        detalhe = f"De: {antes or 'sem plano'}. Para: {depois or 'sem plano'}"
        s.add(AcaoDaAdministracao(cliente_id=id, admin_id=admin, acao="plano", detalhe=detalhe))
    s.commit()
    return ficha(s, id)


@rotas.post("/{id}/suspensao")
def suspender(s: Sessao, admin: Admin, id: Id, pedido: Suspensao) -> Ficha:
    """Encerra as sessões abertas e impede novas. Os dados do cliente continuam guardados."""
    administradora, suspensa_em = bloquear(s, id)
    if administradora:
        raise HTTPException(409, "A conta de administrador não pode ser suspensa")
    if suspensa_em is None:
        s.execute(update(Usuario).where(Usuario.id == id).values(suspensa_em=datetime.now(UTC)))
        s.execute(delete(SessaoDeAcesso).where(SessaoDeAcesso.usuario_id == id))
        motivo = pedido.motivo or None
        s.add(AcaoDaAdministracao(cliente_id=id, admin_id=admin, acao="suspensao", detalhe=motivo))
        s.commit()
    return ficha(s, id)


@rotas.delete("/{id}/suspensao")
def reativar(s: Sessao, admin: Admin, id: Id) -> Ficha:
    """O cliente volta a entrar. O plano fica como estava."""
    _, suspensa_em = bloquear(s, id)
    if suspensa_em is not None:
        s.execute(update(Usuario).where(Usuario.id == id).values(suspensa_em=None))
        s.add(AcaoDaAdministracao(cliente_id=id, admin_id=admin, acao="reativacao"))
        s.commit()
    return ficha(s, id)


def comecar_teste(s: Session, usuario_id: int) -> None:
    """Quem cria a conta ganha o teste grátis, contado a partir de amanhã."""
    fim = datas.hoje() + timedelta(days=DIAS_DE_TESTE)
    s.add(Assinatura(usuario_id=usuario_id, plano="teste", valida_ate=fim))
