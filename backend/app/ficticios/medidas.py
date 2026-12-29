"""Medidas inventadas para os treinos de exemplo, que não têm um arquivo do relógio.

As leituras são sempre iguais para o mesmo treino e passam pelas mesmas contas de um arquivo de verdade.
"""

import math
import random

from ..garmin import metricas
from ..garmin.fit import Leitura

A_CADA_S = 10


def leituras(a: dict) -> list[Leitura]:
    r = random.Random(f"leituras {a['id']}")
    corrida, total = a["modalidade"] == "corrida", a["minutos"] * 60
    metros_por_s = a["km"] * 1000 / total
    trecho_m, valores = a["trechos"]["km"] * 1000, a["trechos"]["valores"]
    forte = a["nome"].startswith("Intervalado")
    morros = [(r.uniform(4, 16), r.randint(1, 5), r.uniform(0, math.tau)) for _ in range(3)]
    subida_da_fc, base = r.uniform(3, 8), 86 if corrida else 88

    def altitude(parte: float) -> float:
        return 1100 + sum(h * (math.sin(math.tau * n * parte + f) - math.sin(f)) for h, n, f in morros)

    lidas = []
    for i in range(int(total // A_CADA_S) + 1):
        t = i * A_CADA_S
        parte = t / total
        valor = valores[min(int(t * metros_por_s // trecho_m), len(valores) - 1)]
        # A FC sobe nos primeiros minutos e continua subindo devagar.
        fc = a["fcMedia"] + subida_da_fc * (parte - 0.5) - 35 * math.exp(-t / 90) + r.gauss(0, 1)
        if forte:
            fc += 9 * math.sin(math.tau * t / 420)
        ladeira = altitude(min(parte + 0.01, 1)) - altitude(max(parte - 0.01, 0))
        lidas.append(
            Leitura(
                segundo=float(t),
                fc=fc,
                cadencia=base + r.gauss(0, 1.2) - ladeira / 3,
                altitude_m=altitude(parte),
                potencia=None if corrida else max(0, valor + 0.6 * ladeira + r.gauss(0, 12)),
                velocidade_m_s=1000 / valor
                if corrida
                else max(3, metros_por_s - ladeira / 10 + r.gauss(0, 0.3)),
            )
        )
    return lidas


def resumo(a: dict, lidas: list[Leitura]) -> dict:
    """Com os nomes da mensagem session, para passar pelos mesmos limites."""
    r = random.Random(f"resumo {a['id']}")
    alturas = [x.altitude_m for x in lidas]
    diferencas = [b - c for c, b in zip(alturas, alturas[1:], strict=False)]
    intenso = sum(a["zonas"][3:])
    sessao = {
        "max_heart_rate": max(x.fc for x in lidas) + 3,
        "total_training_effect": min(5, 1.8 + a["carga"] / 55),
        "total_anaerobic_training_effect": min(5, intenso / 6),
        "total_calories": a["minutos"] * (11.5 if corrida(a) else 9.5),
        "enhanced_avg_respiration_rate": a["fcMedia"] / 4.6,
        "total_ascent": sum(d for d in diferencas if d > 0),
        "total_descent": -sum(d for d in diferencas if d < 0),
        "enhanced_max_altitude": max(alturas),
        "enhanced_max_speed": max(x.velocidade_m_s for x in lidas) * 1.12,
        "avg_temperature": r.randint(19, 27),
        "avg_cadence": sum(x.cadencia for x in lidas) / len(lidas),
        "max_cadence": max(x.cadencia for x in lidas) + 2,
    }
    if corrida(a):
        passos = 2 * sessao["avg_cadence"]
        passada = a["km"] * 1e6 / (passos * a["minutos"])
        return sessao | {
            "avg_step_length": passada,
            "avg_stance_time": r.uniform(238, 256),
            "avg_vertical_oscillation": passada * 0.082,
            "avg_vertical_ratio": 8.2,
        }
    normalizada, limiar = a["potencia"] * 1.06, 250
    return sessao | {
        "avg_power": a["potencia"],
        "max_power": a["potencia"] * 3.9,
        "normalized_power": normalizada,
        "threshold_power": limiar,
        "intensity_factor": normalizada / limiar,
        "training_stress_score": a["minutos"] / 60 * (normalizada / limiar) ** 2 * 100,
    }


def corrida(a: dict) -> bool:
    return a["modalidade"] == "corrida"


def colunas(a: dict) -> dict:
    lidas = leituras(a)
    return {
        "metricas": metricas.resumo(a["modalidade"], resumo(a, lidas)),
        "serie": metricas.serie(a["modalidade"], lidas),
        "deriva_pct": metricas.deriva(a["modalidade"], lidas),
    }


def voltas(a: dict) -> list[dict]:
    """Uma por trecho completo, como o relógio marca sozinho."""
    lidas, metros = leituras(a), a["trechos"]["km"] * 1000
    metros_por_s = a["km"] * 1000 / (a["minutos"] * 60)
    linhas, inicio = [], 0.0
    for numero, valor in enumerate(a["trechos"]["valores"], 1):
        # Na corrida, o valor já é o tempo do quilômetro. No pedal, são os watts.
        duracao = valor if corrida(a) else metros / metros_por_s
        dela = [x for x in lidas if inicio <= x.segundo < inicio + duracao] or lidas[-1:]
        subidas = [b.altitude_m - c.altitude_m for c, b in zip(dela, dela[1:], strict=False)]
        linhas.append(
            {
                "numero": numero,
                "distancia_m": round(metros),
                "duracao_s": round(duracao),
                "fc_media": round(sum(x.fc for x in dela) / len(dela)),
                "potencia_media": None if corrida(a) else valor,
                "fc_maxima": round(max(x.fc for x in dela)),
                "cadencia_media": metricas.cadencia(
                    a["modalidade"], sum(x.cadencia for x in dela) / len(dela)
                ),
                "subida_m": round(sum(d for d in subidas if d > 0)),
            }
        )
        inicio += duracao
    return linhas
