from calendar import monthrange
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import calculos, esquemas
from .banco import Sessao
from .modelos import Atividade, Dia, Mes

rotas = APIRouter(prefix="/api")


def ultimo_dia(s: Session) -> date:
    """O painel conta os períodos a partir do último dia com dados."""
    dia = s.scalar(select(func.max(Dia.data)))
    if dia is None:
        raise HTTPException(404, "Ainda não há dados")
    return dia


def desde(s: Session, inicio: date, fim: date) -> list[Atividade]:
    consulta = select(Atividade).where(Atividade.data_local.between(inicio, fim))
    return list(s.scalars(consulta.order_by(Atividade.data_local, Atividade.id)))


def minutos(segundos: int | None) -> float | None:
    return None if segundos is None else segundos / 60


def resumo(a: Atividade) -> dict:
    corrida = a.modalidade == "corrida"
    return {
        "id": a.id,
        "data": a.data_local,
        "modalidade": a.modalidade,
        "nome": a.nome,
        "km": a.distancia_m / 1000,
        "minutos": a.duracao_s / 60,
        "ritmo_s_km": calculos.ritmo_s_km(a) if corrida else None,
        "velocidade_kmh": None if corrida else calculos.velocidade_kmh(a),
        "fc_media": a.fc_media,
        "carga": a.carga,
        "potencia": a.potencia_media,
    }


def detalhe(a: Atividade) -> dict:
    return resumo(a) | {
        "batimentos_por_km": calculos.batimentos_por_km(a),
        "zonas_min": [z / 60 for z in a.zonas_s] if a.zonas_s else None,
        "trecho_km": a.trecho_m / 1000 if a.trecho_m else None,
        "trechos": a.trechos or [],
    }


@rotas.get("/situacao", response_model=esquemas.Situacao)
def situacao(s: Sessao):
    dia = s.scalar(select(Dia).order_by(Dia.data.desc()).limit(1))
    return {"origem": dia and dia.origem, "ultimo_dia": dia and dia.data}


@rotas.get("/hoje", response_model=esquemas.Hoje)
def hoje(s: Sessao):
    data = ultimo_dia(s)
    datas = [data - timedelta(days=i) for i in range(13, -1, -1)]
    salvos = {d.data: d for d in s.scalars(select(Dia).where(Dia.data >= datas[0]))}
    # Um dia sem registro entra vazio, para o gráfico mostrar a lacuna.
    dias = [salvos.get(d) or Dia(data=d) for d in datas]
    n = dias[-1]
    treino = s.scalar(select(Atividade).order_by(Atividade.data_local.desc(), Atividade.id.desc()).limit(1))
    tem_faixa = n.hrv_faixa_min is not None and n.hrv_faixa_max is not None
    return {
        "data": data,
        "noite": {
            "sono_min": minutos(n.sono_s),
            "pontuacao": n.pontuacao_sono,
            "hrv": n.hrv_ms,
            "fc_repouso": n.fc_repouso,
            "body_battery": n.body_battery_ao_acordar,
            "inicio": n.sono_inicio and n.sono_inicio.strftime("%H:%M"),
            "fim": n.sono_fim and n.sono_fim.strftime("%H:%M"),
            "fases": [{"fase": f["fase"], "minutos": f["segundos"] / 60} for f in n.fases or []],
        },
        "faixa_hrv": {"minimo": n.hrv_faixa_min, "maximo": n.hrv_faixa_max} if tem_faixa else None,
        "posicao_hrv": calculos.posicao_do_hrv(n.hrv_ms, n.hrv_faixa_min, n.hrv_faixa_max),
        "media_sono_14": calculos.media(minutos(d.sono_s) for d in dias),
        "media_pontuacao_14": calculos.media(d.pontuacao_sono for d in dias),
        "media_fc_repouso_7": calculos.media(d.fc_repouso for d in dias[-7:]),
        "dias": [
            {"data": d.data, "sono_min": minutos(d.sono_s), "hrv": d.hrv_ms, "fc_repouso": d.fc_repouso}
            for d in dias
        ],
        "ultimo_treino": resumo(treino) if treino else None,
    }


@rotas.get("/treino", response_model=esquemas.Treino)
def treino(s: Sessao):
    data = ultimo_dia(s)
    # 84 dias de gráfico mais os 42 que a primeira janela precisa olhar para trás.
    atividades = desde(s, data - timedelta(days=84 + 42), data)
    semanas = calculos.semanas_completas(atividades, data, 12)
    quatro_semanas = [a for a in atividades if a.data_local > data - timedelta(days=28)]
    zonas = calculos.minutos_por_zona(quatro_semanas)
    carga = calculos.carga_diaria(atividades, data, 84)
    agora = carga[-1]
    return {
        "semanas": semanas,
        "total_ultima_min": calculos.minutos_da_semana(semanas[-1]),
        "media_anterior_min": round(sum(map(calculos.minutos_da_semana, semanas[-5:-1])) / 4),
        "zonas_min": zonas,
        "percentual_leve": round(sum(zonas[:2]) / sum(zonas) * 100) if sum(zonas) else None,
        "atividades_sem_fc": sum(not a.zonas_s for a in quatro_semanas),
        "carga": carga,
        "diferenca_carga_pct": round((agora["curta"] / agora["longa"] - 1) * 100) if agora["longa"] else None,
    }


@rotas.get("/evolucao", response_model=esquemas.Evolucao)
def evolucao(s: Sessao):
    data = ultimo_dia(s)
    ano, mes = data.year, data.month
    datas = [date(ano - (mes - i < 1), (mes - i - 1) % 12 + 1, 1) for i in range(11, -1, -1)]
    salvos = {m.mes: m for m in s.scalars(select(Mes).where(Mes.mes >= datas[0]))}
    campos = ("vo2_corrida", "vo2_pedal", "ritmo_leve_s_km", "potencia_20min")
    return {"meses": [{"mes": d} | {c: getattr(salvos.get(d), c, None) for c in campos} for d in datas]}


@rotas.get("/atividades", response_model=esquemas.ListaDeAtividades)
def atividades(
    s: Sessao,
    modalidade: esquemas.Modalidade | None = None,
    limite: Annotated[int, Query(ge=1, le=200)] = 12,
    inicio: Annotated[int, Query(ge=0)] = 0,
):
    data = ultimo_dia(s)
    filtro = [Atividade.modalidade == modalidade] if modalidade else []
    contar = select(func.count()).select_from(Atividade)
    recentes = Atividade.data_local.between(data - timedelta(days=27), data)
    consulta = select(Atividade).where(*filtro).order_by(Atividade.data_local.desc(), Atividade.id.desc())
    return {
        "total": s.scalar(contar.where(*filtro)),
        "ultimas_4_semanas": s.scalar(contar.where(recentes)),
        "itens": [resumo(a) for a in s.scalars(consulta.offset(inicio).limit(limite))],
    }


@rotas.get("/atividades/{id}", response_model=esquemas.Detalhe)
def atividade(s: Sessao, id: int):
    a = s.get(Atividade, id)
    if a is None:
        raise HTTPException(404, "Atividade não encontrada")
    return detalhe(a)


@rotas.get("/calendario", response_model=esquemas.Calendario)
def calendario(s: Sessao, mes: Annotated[str | None, Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")] = None):
    hoje = ultimo_dia(s)
    com_dados = {f"{d:%Y-%m}" for d in s.scalars(select(Dia.data))}
    com_dados |= {f"{d:%Y-%m}" for d in s.scalars(select(Atividade.data_local))}
    mes = mes or f"{hoje:%Y-%m}"
    if mes not in com_dados:
        raise HTTPException(404, "Não há dados neste mês")
    ano, numero = int(mes[:4]), int(mes[5:])
    primeiro = date(ano, numero, 1)
    ultimo = date(ano, numero, monthrange(ano, numero)[1])
    treinos: dict[date, list[Atividade]] = {}
    for a in desde(s, primeiro, ultimo):
        treinos.setdefault(a.data_local, []).append(a)
    saude = {d.data: d for d in s.scalars(select(Dia).where(Dia.data.between(primeiro, ultimo)))}

    dias = []
    for i in range(ultimo.day):
        data = primeiro + timedelta(days=i)
        do_dia = treinos.get(data, [])
        carga = sum(a.carga or 0 for a in do_dia)
        d = saude.get(data)
        dias.append(
            {
                "data": data,
                "futuro": data > hoje,
                "carga": carga,
                "nivel": calculos.nivel_de_carga(carga),
                "sono_min": minutos(d.sono_s) if d else None,
                "hrv": d.hrv_ms if d else None,
                "treinos": [resumo(a) for a in do_dia],
            }
        )
    todos = [a for lista in treinos.values() for a in lista]
    return {
        "mes": mes,
        "meses": sorted(com_dados),
        "total_treinos": len(todos),
        "total_min": sum(a.duracao_s for a in todos) / 60,
        # Hoje ainda pode ter treino, então não conta.
        "dias_sem_treino": sum(1 for d in dias if d["data"] < hoje and not d["treinos"]),
        "dias": dias,
    }


@rotas.get("/comparar", response_model=esquemas.Comparacao)
def comparar(s: Sessao, a: int | None = None, b: int | None = None):
    consulta = select(Atividade).where(Atividade.modalidade == "corrida")
    corridas = list(s.scalars(consulta.order_by(Atividade.data_local.desc(), Atividade.id.desc())))
    por_id = {c.id: c for c in corridas}
    for pedido in (a, b):
        if pedido is not None and pedido not in por_id:
            raise HTTPException(404, "Corrida não encontrada")
    par = calculos.par_para_comparar(corridas)
    if par is None:
        return {"opcoes": [resumo(c) for c in corridas], "a": None, "b": None}
    return {
        "opcoes": [resumo(c) for c in corridas],
        "a": detalhe(por_id[a] if a is not None else par[0]),
        "b": detalhe(por_id[b] if b is not None else par[1]),
    }
