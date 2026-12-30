"""Provas e metas anuais. A pessoa cadastra, e o painel calcula o progresso com os treinos e as noites."""

import unicodedata
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import calculos, datas
from .banco import Sessao
from .modelos import Atividade, Marca, Meta, Noite, Prova
from .plano import recusa

DEZ_KM = 10_000
SEMANAS_DE_LONGOES = 8
MESES_DO_GRAFICO = 12
MAIOR_INTEIRO = 2**31 - 1

Id = Annotated[int, Path(ge=1, le=MAIOR_INTEIRO)]
Medida = Literal["distancia_corrida", "distancia_pedal", "noites_de_sono"]


class DadosDaProva(BaseModel):
    nome: str
    data: date
    distancia_m: int
    tempo_desejado_s: int


class DadosDaMeta(BaseModel):
    ano: int
    medida: Medida
    # Metros nas metas de distância, noites na meta de sono
    alvo: int
    sono_minimo_s: int | None = None


class ProvaCadastrada(DadosDaProva):
    id: int
    ritmo_s_km: int
    # Negativo depois da prova
    dias_restantes: int
    # Vazias sem um 10 km recente ou quando a prova já passou
    estimativa_s: int | None
    diferenca_s: int | None


class MetaCadastrada(DadosDaMeta):
    id: int
    sono_minimo_s: int | None
    # Na mesma unidade do alvo
    realizado: int
    falta: int
    percentual: int
    estado: Literal["futura", "em_andamento", "atingida", "encerrada"]


class BaseDaEstimativa(BaseModel):
    atividade_id: int
    data: date
    tempo_10km_s: int


class EstimativaDoMes(BaseModel):
    mes: date
    estimativa_s: int | None


class Longao(BaseModel):
    id: int
    data: date
    distancia_m: int


class Metas(BaseModel):
    ano: int
    # Da próxima para a mais distante, e depois as que já passaram
    provas: list[ProvaCadastrada]
    metas: list[MetaCadastrada]
    base: BaseDaEstimativa | None
    # Só para a próxima prova
    meses: list[EstimativaDoMes]
    longoes: list[Longao]


rotas = APIRouter(prefix="/api/metas", tags=["metas"])


def melhores_10km(s: Session, de: date, ate: date) -> dict[date, BaseDaEstimativa]:
    """O melhor 10 km de cada mês com um."""
    consulta = (
        select(Marca.atividade_id, Atividade.data_local, Marca.valor)
        .join(Atividade)
        .where(Marca.medida == "tempo", Marca.referencia == DEZ_KM, Atividade.data_local.between(de, ate))
        .order_by(Marca.valor, Atividade.data_local)
    )
    melhores: dict[date, BaseDaEstimativa] = {}
    for id_, dia, valor in s.execute(consulta):
        base = BaseDaEstimativa(atividade_id=id_, data=dia, tempo_10km_s=valor)
        melhores.setdefault(dia.replace(day=1), base)
    return melhores


def meses_ate(hoje: date, n: int) -> list[date]:
    meses = [hoje.replace(day=1)]
    while len(meses) < n:
        meses.append((meses[-1] - timedelta(days=1)).replace(day=1))
    return meses[::-1]


def prova_na_tela(p: Prova, base: BaseDaEstimativa | None, hoje: date) -> ProvaCadastrada:
    estimativa = None
    if base and p.data >= hoje:
        estimativa = calculos.riegel(base.tempo_10km_s, DEZ_KM, p.distancia_m)
    return ProvaCadastrada(
        id=p.id,
        nome=p.nome,
        data=p.data,
        distancia_m=p.distancia_m,
        tempo_desejado_s=p.tempo_desejado_s,
        ritmo_s_km=round(p.tempo_desejado_s / (p.distancia_m / 1000)),
        dias_restantes=(p.data - hoje).days,
        estimativa_s=estimativa,
        diferenca_s=None if estimativa is None else estimativa - p.tempo_desejado_s,
    )


def meta_na_tela(s: Session, m: Meta, hoje: date) -> MetaCadastrada:
    ano = (date(m.ano, 1, 1), date(m.ano, 12, 31))
    if m.medida == "noites_de_sono":
        consulta = select(func.count()).where(Noite.data.between(*ano), Noite.duracao_s >= m.sono_minimo_s)
    else:
        modalidade = "corrida" if m.medida == "distancia_corrida" else "pedal"
        consulta = select(func.coalesce(func.sum(Atividade.distancia_m), 0)).where(
            Atividade.data_local.between(*ano), Atividade.modalidade == modalidade
        )
    realizado = s.scalar(consulta)
    if realizado >= m.alvo:
        estado = "atingida"
    elif m.ano > hoje.year:
        estado = "futura"
    else:
        estado = "em_andamento" if m.ano == hoje.year else "encerrada"
    return MetaCadastrada(
        id=m.id,
        ano=m.ano,
        medida=m.medida,
        alvo=m.alvo,
        sono_minimo_s=m.sono_minimo_s,
        realizado=realizado,
        falta=max(m.alvo - realizado, 0),
        # Arredonda para baixo: 100% só quando a meta foi mesmo atingida.
        percentual=realizado * 100 // m.alvo,
        estado=estado,
    )


@rotas.get("")
def metas(s: Sessao) -> Metas:
    hoje = datas.hoje()
    meses = meses_ate(hoje, MESES_DO_GRAFICO)
    dez_km = melhores_10km(s, meses[0], hoje)
    # Um 10 km de antes do mês passado não diz mais como a pessoa está.
    base = dez_km.get(meses[-1]) or dez_km.get(meses[-2])
    provas = sorted(s.scalars(select(Prova)), key=lambda p: (p.data < hoje, abs((p.data - hoje).days), p.id))
    proxima = next((p for p in provas if p.data >= hoje), None)
    return Metas(
        ano=hoje.year,
        provas=[prova_na_tela(p, base, hoje) for p in provas],
        metas=[meta_na_tela(s, m, hoje) for m in s.scalars(select(Meta).order_by(Meta.ano.desc(), Meta.id))],
        base=base,
        meses=[
            EstimativaDoMes(
                mes=mes,
                estimativa_s=calculos.riegel(dez_km[mes].tempo_10km_s, DEZ_KM, proxima.distancia_m)
                if mes in dez_km
                else None,
            )
            for mes in meses
        ]
        if proxima
        else [],
        longoes=longoes(s, hoje) if proxima else [],
    )


def longoes(s: Session, hoje: date) -> list[Longao]:
    corridas = list(s.scalars(select(Atividade).order_by(Atividade.data_local, Atividade.id)))
    tipos = calculos.tipos_de_treino(corridas)
    inicio = hoje - timedelta(weeks=SEMANAS_DE_LONGOES)
    return [
        Longao(id=a.id, data=a.data_local, distancia_m=a.distancia_m)
        for a in corridas
        if a.data_local > inicio and tipos[a.id] == "longao" and a.distancia_m
    ]


# Cadastro


def recusar(**campos: str | None) -> None:
    """Responde com a explicação de cada campo errado."""
    erros = {campo: erro for campo, erro in campos.items() if erro}
    if erros:
        raise HTTPException(422, erros)


def texto_aceito(texto: str) -> bool:
    """Emojis e acentos valem. Caracteres de controle o banco não aceita, e um texto invisível não serve."""
    controle = any(unicodedata.category(c) in ("Cc", "Cs") for c in texto)
    return not controle and any(c.isprintable() for c in texto)


def conferir_prova(s: Session, d: DadosDaProva, data_salva: date | None = None) -> None:
    hoje = datas.hoje()
    nome = d.nome.strip()
    # Ritmo de 1:40 a 60:00 por km, sem dividir, para um número enorme não estourar.
    tempo = None
    if d.distancia_m > 0 and d.tempo_desejado_s * 1000 < 100 * d.distancia_m:
        tempo = "Confira o tempo: o ritmo ficou rápido demais"
    elif d.distancia_m > 0 and d.tempo_desejado_s * 1000 > 3600 * d.distancia_m:
        tempo = "Confira o tempo: o ritmo ficou lento demais"
    data = None
    # Uma prova que já passou pode ter o nome ou o tempo corrigido.
    if d.data < hoje and d.data != data_salva:
        data = "A data precisa ser de hoje em diante"
    elif d.data > hoje + timedelta(days=5 * 366):
        data = "A data precisa ser nos próximos 5 anos"
    recusar(
        nome=recusa(s.info.get("esporte"), "corrida")
        or (None if texto_aceito(nome) and len(nome) <= 80 else "Escreva um nome de até 80 letras"),
        data=data,
        distancia=None if 100 <= d.distancia_m <= 500_000 else "A distância precisa estar entre 0,1 e 500 km",
        tempo=tempo,
    )
    d.nome = nome


def conferir_meta(s: Session, d: DadosDaMeta, ano_salvo: int | None = None) -> None:
    ano, sono = datas.hoje().year, d.medida == "noites_de_sono"
    minimo = d.sono_minimo_s
    if sono:
        alvo = None if 1 <= d.alvo <= 366 else "Escolha de 1 a 366 noites"
    else:
        alvo = None if 1000 <= d.alvo <= 100_000_000 else "A distância precisa estar entre 1 e 100.000 km"
    recusar(
        medida=None if sono else recusa(s.info.get("esporte"), d.medida.removeprefix("distancia_")),
        ano=None if d.ano in (ano, ano + 1, ano_salvo) else f"Escolha {ano} ou {ano + 1}",
        alvo=alvo,
        sono_minimo="Informe de 1 a 14 horas de sono"
        if sono and (minimo is None or not 3600 <= minimo <= 14 * 3600)
        else None,
    )
    if not sono:
        d.sono_minimo_s = None


def guardar(s: Session, item: Prova | Meta, dados: BaseModel) -> None:
    for campo, valor in dados.model_dump().items():
        setattr(item, campo, valor)
    s.add(item)
    try:
        s.commit()
    except IntegrityError:
        s.rollback()
        # A única regra do banco que os dados conferidos ainda podem ferir.
        raise HTTPException(409, {"medida": "Já existe uma meta dessas para este ano"}) from None


def achar(s: Session, tabela: type, id_: int) -> Prova | Meta:
    # Bloqueada, para outro pedido não excluir enquanto este altera.
    item = s.get(tabela, id_, with_for_update=True)
    if item is None:
        raise HTTPException(404, "Este cadastro não existe mais")
    return item


@rotas.post("/provas", status_code=204)
def criar_prova(s: Sessao, dados: DadosDaProva) -> None:
    conferir_prova(s, dados)
    guardar(s, Prova(), dados)


@rotas.put("/provas/{id}", status_code=204)
def editar_prova(s: Sessao, id: Id, dados: DadosDaProva) -> None:
    prova = achar(s, Prova, id)
    conferir_prova(s, dados, prova.data)
    guardar(s, prova, dados)


@rotas.delete("/provas/{id}", status_code=204)
def excluir_prova(s: Sessao, id: Id) -> None:
    s.delete(achar(s, Prova, id))
    s.commit()


@rotas.post("/anuais", status_code=204)
def criar_meta(s: Sessao, dados: DadosDaMeta) -> None:
    conferir_meta(s, dados)
    guardar(s, Meta(), dados)


@rotas.put("/anuais/{id}", status_code=204)
def editar_meta(s: Sessao, id: Id, dados: DadosDaMeta) -> None:
    meta = achar(s, Meta, id)
    conferir_meta(s, dados, meta.ano)
    guardar(s, meta, dados)


@rotas.delete("/anuais/{id}", status_code=204)
def excluir_meta(s: Sessao, id: Id) -> None:
    s.delete(achar(s, Meta, id))
    s.commit()
