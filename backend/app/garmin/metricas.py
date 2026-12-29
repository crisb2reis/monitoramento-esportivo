"""As medidas do arquivo FIT que vão para o detalhe da atividade: o resumo do relógio e as curvas.

O que falta ou é impossível fica sem dado, nunca zero.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise
from statistics import fmean

from .fit import Arquivo, Leitura, dentro

# Pontos de cada curva. O bastante para o tamanho em que ela aparece na tela
PONTOS_DA_SERIE = 120
PASSO_MINIMO_S = 10
KMH = 3.6
# Antes disso, a frequência cardíaca ainda está subindo, e a comparação das metades não diz nada.
DERIVA_MINIMO_S = 40 * 60
# Parte do treino que precisa ter as duas leituras
DERIVA_COBERTURA = 0.8
# Depois de tantos segundos sem registro, a leitura anterior não vale mais.
FALTA_S = 10


@dataclass(frozen=True)
class Medida:
    """Onde a medida está na mensagem session, do nome preferido para o antigo, e o que é possível."""

    campos: tuple[str, ...]
    minimo: float
    maximo: float
    casas: int = 0
    vezes: float = 1


# A cadência fica fora da tabela, porque muda de unidade com a modalidade.
MEDIDAS = {
    "fc_maxima": Medida(("max_heart_rate",), 30, 240),
    "efeito_aerobico": Medida(("total_training_effect",), 0, 5, casas=1),
    "efeito_anaerobico": Medida(("total_anaerobic_training_effect",), 0, 5, casas=1),
    "calorias_kcal": Medida(("total_calories",), 1, 20_000),
    "respiracao_media": Medida(("enhanced_avg_respiration_rate", "avg_respiration_rate"), 4, 100),
    "passada_mm": Medida(("avg_step_length",), 200, 3000),
    "contato_solo_ms": Medida(("avg_stance_time",), 100, 600),
    "oscilacao_vertical_mm": Medida(("avg_vertical_oscillation",), 10, 300),
    "razao_vertical_pct": Medida(("avg_vertical_ratio",), 1, 30, casas=1),
    "subida_m": Medida(("total_ascent",), 0, 20_000),
    "descida_m": Medida(("total_descent",), 0, 20_000),
    "altitude_maxima_m": Medida(("enhanced_max_altitude", "max_altitude"), -450, 9000),
    "velocidade_maxima_kmh": Medida(("enhanced_max_speed", "max_speed"), 1, 144, casas=1, vezes=KMH),
    "temperatura_media_c": Medida(("avg_temperature",), -40, 60),
    "potencia_media": Medida(("avg_power",), 1, 1500),
    "potencia_maxima": Medida(("max_power",), 1, 2500),
    "potencia_normalizada": Medida(("normalized_power",), 1, 1500),
    "limiar_potencia": Medida(("threshold_power",), 50, 700),
    "intensidade": Medida(("intensity_factor",), 0.01, 3, casas=2),
    "tss": Medida(("training_stress_score",), 0.1, 3000),
}
CADENCIAS = {"cadencia_media": "avg", "cadencia_maxima": "max"}
NOMES = (*MEDIDAS, *CADENCIAS)
CURVAS = ("fc", "altitude_m", "cadencia", "potencia", "velocidade_kmh")


def cadencia(modalidade: str, rotacoes: float | None) -> int | None:
    """O relógio conta voltas de uma perna só. Na corrida, o costume é contar os passos das duas.
    Zero quer dizer sem sensor."""
    valor = dentro(rotacoes, 1, 250)
    return None if valor is None else round(valor * (2 if modalidade == "corrida" else 1))


def resumo(modalidade: str, sessao: dict) -> dict:
    """Só as medidas que existem."""
    achadas: dict[str, float] = {}
    for nome, m in MEDIDAS.items():
        for campo in m.campos:
            valor = dentro(sessao.get(campo), -math.inf, math.inf)
            valor = None if valor is None else dentro(valor * m.vezes, m.minimo, m.maximo)
            if valor is not None:
                achadas[nome] = round(valor, m.casas) if m.casas else round(valor)
                break
    for nome, qual in CADENCIAS.items():
        inteira = dentro(sessao.get(f"{qual}_cadence"), 1, 250)
        fracao = dentro(sessao.get(f"{qual}_fractional_cadence"), 0, 1) or 0
        valor = cadencia(modalidade, None if inteira is None else inteira + fracao)
        if valor is not None:
            achadas[nome] = valor
    return achadas


def serie(modalidade: str, leituras: list[Leitura]) -> dict | None:
    """As curvas do treino em até 120 pontos, cada um com a média do seu intervalo."""
    total = leituras[-1].segundo if leituras else 0
    if total < 2 * PASSO_MINIMO_S:
        return None
    passo = max(PASSO_MINIMO_S, math.ceil(total / PONTOS_DA_SERIE / 5) * 5)
    partes: list[list[Leitura]] = [[] for _ in range(math.ceil(total / passo))]
    for x in leituras:
        partes[min(int(x.segundo // passo), len(partes) - 1)].append(x)

    def curva(valor: Callable[[Leitura], float | None], casas: int = 0) -> list[float | None] | None:
        medias = []
        for parte in partes:
            v = [y for x in parte if (y := valor(x)) is not None]
            medias.append((round(fmean(v), casas) if casas else round(fmean(v))) if v else None)
        return medias if any(m is not None for m in medias) else None

    curvas = {
        "fc": curva(lambda x: x.fc),
        "altitude_m": curva(lambda x: x.altitude_m, 1),
        # Zero é quem parou de pedalar ou de correr, e não entra na média.
        "cadencia": curva(lambda x: cadencia(modalidade, x.cadencia)),
        "potencia": curva(lambda x: x.potencia),
    }
    if modalidade == "pedal":
        # Na corrida, a tela já mostra o ritmo por quilômetro.
        curvas["velocidade_kmh"] = curva(
            lambda x: None if x.velocidade_m_s is None else x.velocidade_m_s * KMH, 1
        )
    curvas = {nome: valores for nome, valores in curvas.items() if valores}
    return {"passo_s": passo} | curvas if curvas else None


def deriva(modalidade: str, leituras: list[Leitura]) -> float | None:
    """Quanto o rendimento por batimento caiu da primeira para a segunda metade, em %.

    O rendimento é a velocidade na corrida e a potência no pedal.
    """
    total = leituras[-1].segundo if leituras else 0
    if total < DERIVA_MINIMO_S:
        return None
    # Tempo, rendimento e batimentos de cada metade
    somas = [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]
    for a, b in pairwise(leituras):
        tempo = b.segundo - a.segundo
        rendimento = b.velocidade_m_s if modalidade == "corrida" else b.potencia
        if tempo > FALTA_S or b.fc is None or rendimento is None:
            continue
        metade = somas[b.segundo > total / 2]
        for i, valor in enumerate((1, rendimento, b.fc)):
            metade[i] += valor * tempo
    if any(s[0] < DERIVA_COBERTURA * total / 2 or not s[1] for s in somas):
        return None
    antes, depois = (rendimento / batimentos for _, rendimento, batimentos in somas)
    return round((1 - depois / antes) * 100, 1)


def colunas(modalidade: str, arquivo: Arquivo) -> dict:
    """As colunas da atividade que saem daqui. A deriva e a série são contas do painel."""
    return {
        "metricas": resumo(modalidade, arquivo.sessao) or None,
        "serie": serie(modalidade, arquivo.leituras),
        "deriva_pct": deriva(modalidade, arquivo.leituras),
    }


def voltas(modalidade: str, arquivo: Arquivo) -> list[dict]:
    """As linhas da tabela voltas, com a cadência na unidade da modalidade."""
    return [v | {"cadencia_media": cadencia(modalidade, v["cadencia_media"])} for v in arquivo.voltas]
