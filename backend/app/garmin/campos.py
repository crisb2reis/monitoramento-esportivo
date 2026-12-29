"""Mostra quais dados o Garmin entrega para a sua conta, sem mostrar nem guardar nenhum valor.

uv run python -m app.garmin.campos
"""

import sys
from collections.abc import Callable
from datetime import date, timedelta

from ..config import config
from ..datas import hoje as dia_de_hoje
from . import leitura
from .cliente import Garmin
from .conexao import GarminDesligado
from .conversao import FASES
from .erros import ChaveRecusada, ConsultaRecusada, ErroDoGarmin
from .fit import ArquivoInvalido

DIAS = 28


def situacao(valores: list) -> str:
    """Dos dias ou atividades com registro. Um dia em que o relógio não foi usado não conta como falha."""
    com_dado = sum(v is not None for v in valores)
    if not com_dado:
        return "ausente"
    return "encontrado" if com_dado == len(valores) else "parcial"


def coluna(linhas: list[dict], nome: str) -> str:
    return situacao([x.get(nome) for x in linhas])


def conferir(g: Garmin, hoje: date) -> list[tuple[str, str]]:
    """Pares de dado e situação. Uma consulta recusada não impede as demais."""
    de = hoje - timedelta(days=DIAS - 1)
    resultado: list[tuple[str, str]] = []

    def consultar[T](nome: str, consulta: Callable[[], T], vazio: T) -> T:
        try:
            return consulta()
        except (ConsultaRecusada, ArquivoInvalido) as erro:
            resultado.append((nome, f"falhou: {erro}"))
            return vazio

    noites = consultar("Sono", lambda: leitura.noites(g, de, hoje), [])
    resultado += [
        ("Sono: duração", coluna(noites, "duracao_s")),
        ("Sono: horários", coluna(noites, "fim")),
        ("Sono: pontuação", coluna(noites, "pontuacao")),
    ]
    for fase in FASES:
        totais = [next((f["segundos"] for f in n["fases"] or [] if f["fase"] == fase), None) for n in noites]
        resultado.append((f"Sono: total em {fase}", situacao(totais)))

    hrv = consultar("HRV", lambda: leitura.hrv(g, de, hoje), [])
    resultado += [
        ("HRV: média da noite", coluna(hrv, "media_ms")),
        ("HRV: faixa pessoal", coluna(hrv, "faixa_min")),
    ]

    resumos = consultar("Resumo do dia", lambda: leitura.resumos(g, de, hoje, noites), [])
    resultado += [
        ("FC de repouso", coluna(resumos, "fc_repouso")),
        ("Body Battery ao acordar", coluna(resumos, "body_battery_ao_acordar")),
    ]

    vo2 = consultar("VO2 máx.", lambda: leitura.vo2(g, de, hoje), [])
    atividades = consultar("Atividades", lambda: leitura.atividades(g, de, hoje), [])
    for esporte, nome in (("corrida", "Corrida"), ("pedal", "Pedal")):
        achou_vo2 = any(x[0] == esporte for x in vo2)
        resultado.append((f"{nome}: VO2 máx.", "encontrado" if achou_vo2 else "ausente"))
        lista = [a for a in atividades if a["modalidade"] == esporte]
        if not lista:
            resultado.append((nome, f"sem atividade nos últimos {DIAS} dias"))
            continue
        for campo, titulo in (
            ("distancia_m", "distância"),
            ("fc_media", "FC média"),
            ("potencia_media", "potência média"),
            ("carga", "carga"),
            ("zonas_s", "tempo nas zonas"),
        ):
            resultado.append((f"{nome}: {titulo}", coluna(lista, campo)))
        detalhes = consultar(f"{nome}: arquivo da atividade", lambda a=lista[0]: leitura.detalhes(g, a), None)
        if detalhes:
            serie = "ritmo por km" if esporte == "corrida" else "potência por trecho"
            resultado += [
                (f"{nome}: voltas da última atividade", situacao([detalhes[1] or None])),
                (f"{nome}: {serie} da última atividade", situacao([detalhes[0]["trechos"]])),
            ]

    # Quanto histórico existe: basta saber se há algo perto de um ano atrás.
    antes = hoje - timedelta(days=365)
    mes = (antes - timedelta(days=DIAS - 1), antes)
    for nome, consulta in (("sono", leitura.noites), ("atividades", leitura.atividades)):
        antigos = consultar(f"Histórico de {nome}", lambda c=consulta: c(g, *mes), None)
        if antigos is not None:
            resultado.append((f"Histórico de {nome}, um ano atrás", "encontrado" if antigos else "ausente"))
    return resultado


def principal() -> int:
    chave = config.garmin_personal_api_key.get_secret_value().strip()
    if not chave:
        print(GarminDesligado())
        return 0
    print("Consultando o Garmin. Leva cerca de um minuto.")
    try:
        with Garmin(chave) as g:
            for nome, estado in conferir(g, dia_de_hoje()):
                print(f"{nome}: {estado}")
    except ChaveRecusada as erro:
        print(erro, file=sys.stderr)
        return 1
    except ErroDoGarmin as erro:
        print(f"Parou antes do fim. {erro}", file=sys.stderr)
        return 1
    print("\nNenhum valor foi mostrado ou guardado. Pode copiar esta lista e enviar.")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
