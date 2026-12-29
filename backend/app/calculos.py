"""Fórmulas do painel. Funções puras, usadas por todas as telas."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date, timedelta

from .modelos import Atividade

# Limites de carga do dia que separam os níveis 1, 2 e 3 do calendário.
LIMITES_DE_CARGA = (60, 100)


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


def carga_diaria(atividades: Iterable[Atividade], hoje: date, n: int) -> list[dict]:
    """Média diária de carga em 7 e 42 dias, para cada um dos últimos n dias. Dia sem treino conta zero."""
    por_dia: dict[date, float] = defaultdict(float)
    for a in atividades:
        por_dia[a.data_local] += a.carga or 0

    def janela(dia: date, tamanho: int) -> float:
        return sum(por_dia.get(dia - timedelta(days=i), 0) for i in range(tamanho)) / tamanho

    dias = [hoje - timedelta(days=i) for i in range(n - 1, -1, -1)]
    return [{"data": d, "curta": janela(d, 7), "longa": janela(d, 42)} for d in dias]


def nivel_de_carga(carga: float) -> int:
    if carga <= 0:
        return 0
    return 1 + sum(carga >= limite for limite in LIMITES_DE_CARGA)


def posicao_do_hrv(hrv: int | None, minimo: int | None, maximo: int | None) -> str | None:
    if hrv is None or minimo is None or maximo is None:
        return None
    return "abaixo" if hrv < minimo else "acima" if hrv > maximo else "dentro"


def ritmo_s_km(a: Atividade) -> int | None:
    return round(a.duracao_s / (a.distancia_m / 1000)) if a.distancia_m else None


def velocidade_kmh(a: Atividade) -> float | None:
    if not a.distancia_m or not a.duracao_s:
        return None
    return (a.distancia_m / 1000) / (a.duracao_s / 3600)


def batimentos_por_km(a: Atividade) -> int | None:
    """FC média vezes minutos, dividido pelos km. Menor = menos esforço para a mesma distância."""
    if a.fc_media is None or not a.distancia_m:
        return None
    return round(a.fc_media * (a.duracao_s / 60) / (a.distancia_m / 1000))


def par_para_comparar(corridas: Sequence[Atividade]) -> tuple[Atividade, Atividade] | None:
    """A corrida mais recente e outra de distância parecida, de preferência 28 dias ou mais antes."""
    if len(corridas) < 2:
        return None
    ordenadas = sorted(corridas, key=lambda a: (a.data_local, a.id))
    recente, outras = ordenadas[-1], ordenadas[:-1]
    antigas = [a for a in outras if (recente.data_local - a.data_local).days >= 28] or outras
    return recente, min(antigas, key=lambda a: abs(a.distancia_m - recente.distancia_m))
