"""Fórmulas do painel. Funções puras, usadas por todas as telas."""

from collections import defaultdict, deque
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, timedelta
from statistics import median

from .modelos import Atividade, Volta

# Limites de carga do dia que separam os níveis 1, 2 e 3 do calendário.
LIMITES_DE_CARGA = (60, 100)


# Recordes. Distância em metros: o menor tempo aceito em segundos, um pouco abaixo dos recordes mundiais.
TEMPO_MINIMO_S = {1_000: 125, 5_000: 750, 10_000: 1_560, 15_000: 2_420}
# Duração em segundos: a maior potência média aceita em watts, um pouco acima dos melhores do mundo.
POTENCIA_MAXIMA_W = {
    5: 2_500,
    15: 2_000,
    30: 1_500,
    60: 1_100,
    120: 900,
    300: 700,
    600: 620,
    1_200: 570,
    3_600: 500,
}

# Classificação do treino. docs/calculos.md explica a regra.
TIPOS = {
    "corrida": ("longao", "rodagem_leve", "intervalado"),
    "pedal": ("pedal_longo", "pedal_resistencia"),
}
PARTE_INTENSA = 0.25
SEMPRE_LONGO_S = {"corrida": 90 * 60, "pedal": 150 * 60}
MAIS_LONGO_QUE_O_COSTUME = 1.3
DIAS_DO_COSTUME = 42
TREINOS_PARA_TER_COSTUME = 5


def media(valores: Iterable[float | None]) -> float | None:
    """Média do que existe. Dias sem dado ficam de fora."""
    v = [x for x in valores if x is not None]
    return sum(v) / len(v) if v else None


def inicio_da_semana(dia: date) -> date:
    return dia - timedelta(days=dia.weekday())


def semanas_completas(atividades: Sequence[Atividade], hoje: date, n: int) -> list[dict]:
    """As últimas n semanas de segunda a domingo antes da semana de hoje."""
    atual = inicio_da_semana(hoje)
    semanas = []
    for i in range(n, 0, -1):
        inicio = atual - timedelta(weeks=i)
        fim = inicio + timedelta(days=6)
        da_semana = [a for a in atividades if inicio <= a.data_local <= fim]
        semana = {"inicio": inicio, "fim": fim, "quantidade": len(da_semana)}
        for modalidade in ("corrida", "pedal"):
            m = [a for a in da_semana if a.modalidade == modalidade]
            semana[modalidade] = {
                "km": sum(a.distancia_m or 0 for a in m) / 1000,
                "minutos": round(sum(a.duracao_s for a in m) / 60),
            }
        semanas.append(semana)
    return semanas


def minutos_da_semana(semana: dict) -> int:
    return semana["corrida"]["minutos"] + semana["pedal"]["minutos"]


def minutos_por_zona(atividades: Iterable[Atividade]) -> list[float]:
    totais = [0.0] * 5
    for a in atividades:
        for z, segundos in enumerate(a.zonas_s or []):
            totais[z] += segundos / 60
    return totais


def carga_diaria(atividades: Iterable[Atividade], hoje: date, n: int, inicio: date) -> list[dict]:
    """Média diária de carga em 7 e 42 dias, para cada um dos últimos n dias. Dia sem treino conta zero.

    A janela que começa antes de `inicio`, o primeiro dia com dados, fica vazia: ela pareceria mais leve.
    """
    por_dia: dict[date, float] = defaultdict(float)
    for a in atividades:
        por_dia[a.data_local] += a.carga or 0

    def janela(dia: date, tamanho: int) -> float | None:
        if dia - timedelta(days=tamanho - 1) < inicio:
            return None
        return sum(por_dia.get(dia - timedelta(days=i), 0) for i in range(tamanho)) / tamanho

    dias = [hoje - timedelta(days=i) for i in range(n - 1, -1, -1)]
    return [{"data": d, "curta": janela(d, 7), "longa": janela(d, 42)} for d in dias]


def tipos_de_treino(atividades: Iterable[Atividade]) -> dict[int, str | None]:
    """O tipo de cada atividade, pelo id. A escolha da pessoa vale mais que a regra.

    Precisa receber o histórico inteiro, porque "longo" depende do que era costume antes de cada treino.
    """
    tipos: dict[int, str | None] = {}
    anteriores: dict[str, deque[tuple[date, int]]] = {m: deque() for m in TIPOS}
    do_dia: dict[str, list[tuple[date, int]]] = {m: [] for m in TIPOS}
    for a in sorted(atividades, key=lambda a: (a.data_local, a.id)):
        antes, hoje = anteriores[a.modalidade], do_dia[a.modalidade]
        # Treinos do mesmo dia não contam um para o outro.
        if hoje and hoje[0][0] < a.data_local:
            antes.extend(hoje)
            hoje.clear()
        while antes and (a.data_local - antes[0][0]).days > DIAS_DO_COSTUME:
            antes.popleft()
        tipos[a.id] = a.tipo_manual or _classificar(a, [duracao for _, duracao in antes])
        hoje.append((a.data_local, a.duracao_s))
    return tipos


def _classificar(a: Atividade, duracoes_anteriores: list[int]) -> str | None:
    zonas = a.zonas_s if a.zonas_s and sum(a.zonas_s) else None
    if a.modalidade == "corrida" and zonas and sum(zonas[3:]) / sum(zonas) >= PARTE_INTENSA:
        return "intervalado"
    longo = a.duracao_s >= SEMPRE_LONGO_S[a.modalidade] or (
        len(duracoes_anteriores) >= TREINOS_PARA_TER_COSTUME
        and a.duracao_s >= MAIS_LONGO_QUE_O_COSTUME * median(duracoes_anteriores)
    )
    if a.modalidade == "pedal":
        return "pedal_longo" if longo else "pedal_resistencia"
    if longo:
        return "longao"
    # Sem frequência cardíaca não dá para saber se a corrida foi leve.
    return "rodagem_leve" if zonas else None


def nivel_de_carga(carga: float) -> int:
    if carga <= 0:
        return 0
    return 1 + sum(carga >= limite for limite in LIMITES_DE_CARGA)


def posicao_do_hrv(hrv: int | None, minimo: int | None, maximo: int | None) -> str | None:
    if hrv is None or minimo is None or maximo is None:
        return None
    return "abaixo" if hrv < minimo else "acima" if hrv > maximo else "dentro"


def ritmo_s_km(a: Atividade | Volta) -> int | None:
    return round(a.duracao_s / (a.distancia_m / 1000)) if a.distancia_m else None


def velocidade_kmh(a: Atividade | Volta) -> float | None:
    if not a.distancia_m or not a.duracao_s:
        return None
    return (a.distancia_m / 1000) / (a.duracao_s / 3600)


def batimentos_por_km(a: Atividade) -> int | None:
    """FC média vezes minutos, dividido pelos km. Menor = menos esforço para a mesma distância."""
    if a.fc_media is None or not a.distancia_m:
        return None
    return round(a.fc_media * (a.duracao_s / 60) / (a.distancia_m / 1000))


def ritmo_leve_por_mes(atividades: Iterable[Atividade], tipos: Mapping[int, str | None]) -> dict[date, int]:
    """Tempo total dividido pela distância total das rodagens leves de cada mês."""
    leves: dict[date, list[Atividade]] = defaultdict(list)
    for a in atividades:
        if tipos[a.id] == "rodagem_leve" and a.distancia_m:
            leves[a.data_local.replace(day=1)].append(a)
    return {
        mes: round(sum(a.duracao_s for a in do_mes) / sum(a.distancia_m / 1000 for a in do_mes))
        for mes, do_mes in leves.items()
    }


def par_para_comparar(corridas: Sequence[Atividade]) -> tuple[Atividade, Atividade] | None:
    """A corrida mais recente e outra de distância parecida, de preferência 28 dias ou mais antes."""
    if len(corridas) < 2:
        return None
    # No mesmo dia vale o horário. Sem horário, vai para o começo do dia.
    ordenadas = sorted(corridas, key=lambda a: (a.data_local, a.inicio is not None, a.inicio or 0, a.id))
    recente, outras = ordenadas[-1], ordenadas[:-1]
    antigas = [a for a in outras if (recente.data_local - a.data_local).days >= 28] or outras
    return recente, min(antigas, key=lambda a: abs(a.distancia_m - recente.distancia_m))


def riegel(tempo_s: int, distancia_m: int, outra_m: int) -> int:
    """Estima o tempo em outra distância. A fórmula supõe treino adequado para ela."""
    return round(tempo_s * (outra_m / distancia_m) ** 1.06)
