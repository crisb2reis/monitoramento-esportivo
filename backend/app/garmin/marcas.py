"""Os melhores trechos contínuos de uma atividade: tempo por distância e potência por duração.

Aqui o relógio não para nas pausas: um trecho com parada no meio não é contínuo e fica mais lento.
"""

from bisect import bisect_left, bisect_right
from itertools import accumulate, pairwise

from ..calculos import DURACOES_S, TEMPO_MINIMO_S
from .fit import Arquivo, Ponto

# Mais rápido do que isso entre dois pontos de uma corrida é salto do GPS, em metros por segundo.
SALTO = 12
# Acima disso, em watts, é falha do medidor.
POTENCIA_MAXIMA = 2_500
# Depois de tantos segundos sem registro, não se sabe a potência do intervalo.
FALTA_S = 10


def _em(x: float, xs: list[float], ys: list[float], direita: bool) -> float:
    """O valor de y em x, na reta entre dois pontos. Onde x fica parado, escolhe a ponta pedida."""
    i = bisect_right(xs, x) if direita else bisect_left(xs, x)
    if i == 0:
        return ys[0]
    if i == len(xs):
        return ys[-1]
    parte = (x - xs[i - 1]) / (xs[i] - xs[i - 1])
    return ys[i - 1] + parte * (ys[i] - ys[i - 1])


def _sem_saltos(pontos: list[Ponto]) -> list[list[Ponto]]:
    """Corta a corrida em cada salto do GPS. Nenhum trecho pode passar por cima dele."""
    partes = [pontos[:1]]
    for a, b in pairwise(pontos):
        if b.distancia_m - a.distancia_m > SALTO * max(b.relogio - a.relogio, 1):
            partes.append([])
        partes[-1].append(b)
    return partes


def melhor_tempo(pontos: list[Ponto], metros: int) -> int | None:
    """O menor tempo para percorrer a distância. O melhor trecho sempre começa ou termina em um ponto."""
    tempos = []
    for parte in _sem_saltos(pontos):
        d, t = [p.distancia_m for p in parte], [p.relogio for p in parte]
        for distancia, instante in zip(d, t, strict=True):
            if distancia + metros <= d[-1]:
                tempos.append(_em(distancia + metros, d, t, direita=False) - instante)
            if distancia - metros >= d[0]:
                tempos.append(instante - _em(distancia - metros, d, t, direita=True))
    possiveis = [round(x) for x in tempos if x >= TEMPO_MINIMO_S[metros]]
    return min(possiveis, default=None)


def melhor_potencia(potencias: list[tuple[float, int | None]], segundos: int) -> int | None:
    """A maior potência média na duração. O que falta ou é absurdo conta zero e nunca vira recorde."""
    if not any(w for _, w in potencias) or potencias[-1][0] - potencias[0][0] < segundos:
        return None
    t = [x for x, _ in potencias]
    trabalho = [0.0] + [
        w * (b - a) if w is not None and 0 <= w <= POTENCIA_MAXIMA and b - a <= FALTA_S else 0.0
        for (a, _), (b, w) in pairwise(potencias)
    ]
    soma = list(accumulate(trabalho))
    medias = [0.0]
    for instante, feito in zip(t, soma, strict=True):
        if instante + segundos <= t[-1]:
            medias.append((_em(instante + segundos, t, soma, direita=True) - feito) / segundos)
        if instante - segundos >= t[0]:
            medias.append((feito - _em(instante - segundos, t, soma, direita=True)) / segundos)
    return round(max(medias)) or None


def melhores(modalidade: str, arquivo: Arquivo) -> list[dict]:
    """As linhas da tabela melhores_marcas, sem a atividade."""
    if modalidade == "corrida":
        medida = "tempo"
        valores = {m: melhor_tempo(arquivo.pontos, m) for m in TEMPO_MINIMO_S}
    else:
        medida = "potencia"
        valores = {s: melhor_potencia(arquivo.potencias, s) for s in DURACOES_S}
    return [{"medida": medida, "referencia": r, "valor": v} for r, v in valores.items() if v is not None]
