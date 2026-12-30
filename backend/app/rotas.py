from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query
from sqlalchemy import Date, exists, func, select
from sqlalchemy.orm import Session

from . import calculos, datas, esquemas
from .banco import Sessao
from .datas import relogio_local
from .modelos import Atividade, Hrv, Marca, Mes, Noite, Progresso, ResumoDiario, Volta

rotas = APIRouter(prefix="/api")

MAIOR_INTEIRO = 2**31 - 1
Id = Annotated[int, Path(ge=1, le=MAIOR_INTEIRO)]
IdOpcional = Annotated[int | None, Query(ge=1, le=MAIOR_INTEIRO)]

# Mais de dez anos de treinos em uma única lista.
MAXIMO_DE_ATIVIDADES = 5000

# O Garmin entrega do mais novo para o mais antigo, então o id não diz a ordem dentro do dia.
MAIS_ANTIGA = (Atividade.data_local, Atividade.inicio.asc().nulls_last(), Atividade.id)
MAIS_RECENTE = (Atividade.data_local.desc(), Atividade.inicio.desc().nulls_last(), Atividade.id.desc())

# As medidas mensais que cada plano de um esporte não mostra.
FORA_DO_PLANO = {"corrida": ("vo2_pedal", "potencia_20min"), "pedal": ("vo2_corrida", "ritmo_leve_s_km")}

# Um registro por dia em cada uma.
DIARIAS = (Noite, Hrv, ResumoDiario)


def ultima_data(s: Session) -> date | None:
    # As atividades contam: há quem só use o relógio para treinar.
    colunas = (*(t.data for t in DIARIAS), Atividade.data_local)
    return max(filter(None, (s.scalar(select(func.max(c))) for c in colunas)), default=None)


def ultimo_dia(s: Session) -> date:
    """O painel conta os períodos a partir do último dia com dados."""
    dia = ultima_data(s)
    if dia is None:
        raise HTTPException(404, "Ainda não há dados")
    return dia


@dataclass(frozen=True)
class Dia:
    """Noite, HRV e resumo de uma data. O que não foi registrado fica vazio e vira lacuna no gráfico."""

    data: date
    noite: Noite
    hrv: Hrv
    resumo: ResumoDiario


def dias_entre(s: Session, inicio: date, fim: date) -> list[Dia]:
    por_tabela = [
        {x.data: x for x in s.scalars(select(t).where(t.data.between(inicio, fim)))} for t in DIARIAS
    ]
    datas = [inicio + timedelta(days=i) for i in range((fim - inicio).days + 1)]
    return [
        Dia(d, *(salvos.get(d) or t(data=d) for t, salvos in zip(DIARIAS, por_tabela, strict=True)))
        for d in datas
    ]


def horario(n: Noite, instante: datetime | None) -> str | None:
    return None if instante is None else f"{relogio_local(instante, n.desvio_utc_min):%H:%M}"


def desde(s: Session, inicio: date, fim: date) -> list[Atividade]:
    consulta = select(Atividade).where(Atividade.data_local.between(inicio, fim))
    return list(s.scalars(consulta.order_by(*MAIS_ANTIGA)))


def minutos(segundos: int | None) -> float | None:
    return None if segundos is None else segundos / 60


def resumo(a: Atividade) -> dict:
    corrida = a.modalidade == "corrida"
    return {
        "id": a.id,
        "data": a.data_local,
        "modalidade": a.modalidade,
        "nome": a.nome,
        "km": a.distancia_m / 1000 if a.distancia_m else None,
        "minutos": a.duracao_s / 60,
        "ritmo_s_km": calculos.ritmo_s_km(a) if corrida else None,
        "velocidade_kmh": None if corrida else calculos.velocidade_kmh(a),
        "fc_media": a.fc_media,
        "carga": a.carga,
        "potencia": a.potencia_media,
    }


def tipos(s: Session) -> dict[int, str | None]:
    """Calculados a cada consulta: mudar, incluir ou apagar uma atividade já vale para todas as telas."""
    campos = (Atividade.id, Atividade.modalidade, Atividade.data_local, Atividade.duracao_s)
    return calculos.tipos_de_treino(s.execute(select(*campos, Atividade.zonas_s, Atividade.tipo_manual)))


def inicio_dos_treinos(s: Session) -> date:
    """O dia a partir do qual a falta de treino quer dizer descanso, e não dado que ainda não chegou."""
    colunas = (Atividade.data_local, *(t.data for t in DIARIAS))
    primeiro = min(filter(None, (s.scalar(select(func.min(c))) for c in colunas)), default=date.max)
    lidos = dict(s.execute(select(Progresso.tipo, Progresso.de)).all())
    # O sono pode ter chegado antes das atividades.
    return max(primeiro, lidos.get("atividades", date.max)) if lidos else primeiro


def detalhe(a: Atividade, tipo: str | None) -> dict:
    return resumo(a) | {
        "tipo": tipo,
        "tipo_corrigido": a.tipo_manual is not None,
        "batimentos_por_km": calculos.batimentos_por_km(a),
        "zonas_min": [z / 60 for z in a.zonas_s] if a.zonas_s else None,
        "trecho_km": a.trecho_m / 1000 if a.trecho_m else None,
        "trechos": a.trechos or [],
        "metricas": {nome: (a.metricas or {}).get(nome) for nome in esquemas.Metricas.model_fields},
        # Num intervalado, o esforço muda de propósito, e comparar as metades não diz nada.
        "deriva_pct": None if tipo == "intervalado" else a.deriva_pct,
    }


def curvas(a: Atividade) -> dict | None:
    if not a.serie:
        return None
    return {nome: a.serie.get(nome, []) for nome in esquemas.Serie.model_fields}


def volta(a: Atividade, v: Volta) -> dict:
    corrida = a.modalidade == "corrida"
    return {
        "numero": v.numero,
        "km": v.distancia_m / 1000,
        "segundos": v.duracao_s,
        "ritmo_s_km": calculos.ritmo_s_km(v) if corrida else None,
        "velocidade_kmh": None if corrida else calculos.velocidade_kmh(v),
        "fc_media": v.fc_media,
        "fc_maxima": v.fc_maxima,
        "cadencia_media": v.cadencia_media,
        "potencia_media": v.potencia_media,
        "subida_m": v.subida_m,
    }


@rotas.get("/situacao", response_model=esquemas.Situacao)
def situacao(s: Sessao):
    dia = ultima_data(s)
    colunas = (*(t.data for t in DIARIAS), Atividade.data_local)
    origens = (s.scalar(select(c.class_.origem).where(c == dia).limit(1)) for c in colunas)
    origem = next(filter(None, origens), None)
    # Um treino enviado hoje não muda a fonte do resto, que continua sendo o Garmin.
    if origem == "arquivo" and any(
        s.scalar(select(exists().where(c.class_.origem == "garmin"))) for c in colunas
    ):
        origem = "garmin"
    return {"origem": origem, "ultimo_dia": dia, "esporte": s.info.get("esporte")}


@rotas.get("/hoje", response_model=esquemas.Hoje)
def hoje(s: Sessao):
    data = ultimo_dia(s)
    dias = dias_entre(s, data - timedelta(days=13), data)
    n, hrv, resumo_do_dia = dias[-1].noite, dias[-1].hrv, dias[-1].resumo
    treino = s.scalar(select(Atividade).order_by(*MAIS_RECENTE).limit(1))
    # A faixa muda devagar. Enquanto a da última noite não chega, vale a mais recente destes dias.
    faixas = ((d.hrv.faixa_min, d.hrv.faixa_max) for d in reversed(dias))
    minimo, maximo = next((f for f in faixas if None not in f), (None, None))
    # Os dados fictícios terminam em uma data fixa, então não estão atrasados.
    dia_atual = data if situacao(s)["origem"] == "ficticio" else max(data, datas.hoje())
    return {
        "data": data,
        "hoje": dia_atual,
        "noite_chegou": data == dia_atual and n.duracao_s is not None,
        "ultima_noite": s.scalar(select(func.max(Noite.data)).where(Noite.duracao_s.is_not(None))),
        "noite": {
            "sono_min": minutos(n.duracao_s),
            "pontuacao": n.pontuacao,
            "hrv": hrv.media_ms,
            "fc_repouso": resumo_do_dia.fc_repouso,
            "body_battery": resumo_do_dia.body_battery_ao_acordar,
            "inicio": horario(n, n.inicio),
            "fim": horario(n, n.fim),
            "fases": [{"fase": f["fase"], "minutos": f["segundos"] / 60} for f in n.fases or []],
            "fases_em_ordem": not any(f.get("total") for f in n.fases or []),
        },
        "faixa_hrv": {"minimo": minimo, "maximo": maximo} if minimo is not None else None,
        "posicao_hrv": calculos.posicao_do_hrv(hrv.media_ms, minimo, maximo),
        "media_sono_14": calculos.media(minutos(d.noite.duracao_s) for d in dias),
        "media_pontuacao_14": calculos.media(d.noite.pontuacao for d in dias),
        "media_fc_repouso_7": calculos.media(d.resumo.fc_repouso for d in dias[-7:]),
        "dias": [
            {
                "data": d.data,
                "sono_min": minutos(d.noite.duracao_s),
                "pontuacao": d.noite.pontuacao,
                "hrv": d.hrv.media_ms,
                "fc_repouso": d.resumo.fc_repouso,
            }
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
    inicio = inicio_dos_treinos(s)
    carga = calculos.carga_diaria(atividades, data, 84, inicio)
    agora = carga[-1]
    tem_4_semanas = inicio <= semanas[-5]["inicio"]
    media_anterior = round(sum(map(calculos.minutos_da_semana, semanas[-5:-1])) / 4)
    return {
        "semanas": semanas,
        "total_ultima_min": calculos.minutos_da_semana(semanas[-1]),
        "media_anterior_min": media_anterior if tem_4_semanas else None,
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
    calculados = {
        "ritmo_leve_s_km": calculos.ritmo_leve_por_mes(desde(s, datas[0], data), tipos(s)),
        "potencia_20min": potencia_por_mes(s, 20 * 60),
    }
    meses = []
    for d in datas:
        m = salvos.get(d)
        meses.append({"mes": d, "vo2_corrida": m and m.vo2_corrida, "vo2_pedal": m and m.vo2_pedal})
        for campo, por_mes in calculados.items():
            # Só os dados fictícios têm valores prontos, para os meses sem atividades de exemplo.
            meses[-1][campo] = por_mes.get(d) or getattr(m, campo, None)
        # Esta tabela guarda os dois esportes na mesma linha, então o filtro do plano não a alcança.
        for campo in FORA_DO_PLANO.get(s.info.get("esporte"), ()):
            meses[-1][campo] = None
    return {"meses": meses}


def potencia_por_mes(s: Session, segundos: int) -> dict[date, int]:
    mes = func.date_trunc("month", Atividade.data_local).cast(Date)
    consulta = select(mes, func.max(Marca.valor)).join(Atividade).group_by(mes)
    return dict(s.execute(consulta.where(Marca.medida == "potencia", Marca.referencia == segundos)).all())


@rotas.get("/atividades", response_model=esquemas.ListaDeAtividades)
def atividades(
    s: Sessao,
    modalidade: esquemas.Modalidade | None = None,
    limite: Annotated[int, Query(ge=1, le=MAXIMO_DE_ATIVIDADES)] = 12,
    inicio: Annotated[int, Query(ge=0, le=MAIOR_INTEIRO)] = 0,
):
    data = ultimo_dia(s)
    filtro = [Atividade.modalidade == modalidade] if modalidade else []
    contar = select(func.count()).select_from(Atividade)
    recentes = Atividade.data_local.between(data - timedelta(days=27), data)
    consulta = select(Atividade).where(*filtro).order_by(*MAIS_RECENTE)
    return {
        "total": s.scalar(contar.where(*filtro)),
        "ultimas_4_semanas": s.scalar(contar.where(recentes)),
        "itens": [resumo(a) for a in s.scalars(consulta.offset(inicio).limit(limite))],
    }


@rotas.get("/atividades/{id}", response_model=esquemas.DetalheCompleto)
def atividade(s: Sessao, id: Id):
    a = s.get(Atividade, id)
    if a is None:
        raise HTTPException(404, "Atividade não encontrada")
    voltas = s.scalars(select(Volta).where(Volta.atividade_id == id).order_by(Volta.numero))
    return detalhe(a, tipos(s)[a.id]) | {
        "origem": a.origem,
        "percurso": a.percurso or [],
        "serie": curvas(a),
        "voltas": [volta(a, v) for v in voltas],
    }


@rotas.put("/atividades/{id}/tipo", response_model=esquemas.Detalhe)
def corrigir_tipo(s: Sessao, id: Id, escolha: esquemas.EscolhaDeTipo):
    a = s.get(Atividade, id)
    if a is None:
        raise HTTPException(404, "Atividade não encontrada")
    if escolha.tipo and escolha.tipo not in calculos.TIPOS[a.modalidade]:
        raise HTTPException(422, "Este tipo não existe nesta modalidade")
    a.tipo_manual = escolha.tipo
    s.commit()
    return detalhe(a, tipos(s)[a.id])


@rotas.get("/calendario", response_model=esquemas.Calendario)
def calendario(s: Sessao, mes: Annotated[str | None, Query(pattern=r"^20[0-9]{2}-(0[1-9]|1[0-2])$")] = None):
    hoje = ultimo_dia(s)
    colunas = (Atividade.data_local, *(t.data for t in DIARIAS))
    com_dados = {f"{d:%Y-%m}" for coluna in colunas for d in s.scalars(select(coluna))}
    mes = mes or f"{hoje:%Y-%m}"
    if mes not in com_dados:
        raise HTTPException(404, "Não há dados neste mês")
    ano, numero = int(mes[:4]), int(mes[5:])
    primeiro = date(ano, numero, 1)
    ultimo = date(ano, numero, monthrange(ano, numero)[1])
    treinos: dict[date, list[Atividade]] = {}
    for a in desde(s, primeiro, ultimo):
        treinos.setdefault(a.data_local, []).append(a)

    inicio = inicio_dos_treinos(s)
    dias = []
    for d in dias_entre(s, primeiro, ultimo):
        do_dia = treinos.get(d.data, [])
        cargas = [a.carga for a in do_dia if a.carga is not None]
        # Treino sem carga registrada é diferente de dia sem treino.
        carga = None if do_dia and not cargas else sum(cargas)
        dias.append(
            {
                "data": d.data,
                "futuro": d.data > hoje,
                "carga": carga,
                "antes_dos_dados": d.data < inicio and not do_dia,
                # Arredonda para combinar com o número que a tela mostra.
                "nivel": calculos.nivel_de_carga(round(carga or 0)),
                "sono_min": minutos(d.noite.duracao_s),
                "hrv": d.hrv.media_ms,
                "treinos": [resumo(a) for a in do_dia],
            }
        )
    todos = [a for lista in treinos.values() for a in lista]
    return {
        "mes": mes,
        "meses": sorted(com_dados),
        "total_treinos": len(todos),
        "total_min": sum(a.duracao_s for a in todos) / 60,
        # Hoje ainda pode ter treino, então não conta. Antes do primeiro dia com dados, não se sabe.
        "dias_sem_treino": sum(1 for d in dias if inicio <= d["data"] < hoje and not d["treinos"]),
        "limites_de_carga": calculos.LIMITES_DE_CARGA,
        "dias": dias,
    }


@rotas.get("/comparar", response_model=esquemas.Comparacao)
def comparar(s: Sessao, a: IdOpcional = None, b: IdOpcional = None):
    consulta = select(Atividade).where(Atividade.modalidade == "corrida", Atividade.distancia_m > 0)
    corridas = list(s.scalars(consulta.order_by(*MAIS_RECENTE)))
    por_id = {c.id: c for c in corridas}
    for pedido in (a, b):
        if pedido is not None and pedido not in por_id:
            raise HTTPException(404, "Corrida não encontrada")
    por_tipo = tipos(s)
    # Um endereço salvo continua valendo, mesmo que o treino tenha deixado de ser longão.
    opcoes = [c for c in corridas if por_tipo[c.id] == "longao" or c.id in (a, b)]
    par = calculos.par_para_comparar(opcoes)
    if par is None:
        return {"opcoes": [resumo(c) for c in opcoes], "a": None, "b": None}
    # Com só um lado no endereço, o outro vem da sugestão, sem repetir o mesmo treino.
    um = por_id[a] if a is not None else next(c for c in par if c.id != b)
    outro = por_id[b] if b is not None else next(c for c in reversed(par) if c.id != um.id)
    x, y = (detalhe(c, por_tipo[c.id]) for c in (um, outro))
    return {"opcoes": [resumo(c) for c in opcoes], "a": x, "b": y}


def marcas_entre(s: Session, medida: str, referencia: int, de: date, ate: date) -> list[dict]:
    consulta = select(Marca.atividade_id, Atividade.data_local.label("data"), Marca.valor).join(Atividade)
    filtro = (Marca.medida == medida, Marca.referencia == referencia, Atividade.data_local.between(de, ate))
    return [dict(m._mapping) for m in s.execute(consulta.where(*filtro))]


@rotas.get("/recordes", response_model=esquemas.Recordes)
def recordes(s: Sessao):
    hoje = ultimo_dia(s)
    corrida = []
    for metros in calculos.TEMPO_MINIMO_S:
        marcas = marcas_entre(s, "tempo", metros, date(hoje.year, 1, 1), hoje)
        # No empate fica a primeira vez que a marca foi feita.
        atual = min(marcas, key=lambda m: (m["valor"], m["data"]), default=None)
        antes = [m for m in marcas if atual and m["data"] < atual["data"]]
        anterior = min(antes, key=lambda m: (m["valor"], m["data"]), default=None)
        recente = anterior is not None and atual["data"] > hoje - timedelta(days=30)
        corrida.append({"metros": metros, "atual": atual, "anterior": anterior, "recente": recente})
    potencia = []
    for segundos in calculos.POTENCIA_MAXIMA_W:
        maiores = [
            max((m["valor"] for m in marcas_entre(s, "potencia", segundos, de, ate)), default=None)
            for de, ate in (
                (hoje - timedelta(days=89), hoje),
                (hoje - timedelta(days=179), hoje - timedelta(days=90)),
            )
        ]
        potencia.append({"segundos": segundos, "atual": maiores[0], "anterior": maiores[1]})
    return {"ano": hoje.year, "corrida": corrida, "potencia": potencia}
