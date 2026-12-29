"""Dados de um período já com as colunas do banco. Um dia sem dado simplesmente não aparece."""

import logging
from collections.abc import Callable
from datetime import date, timedelta

from . import conversao, fit, marcas, metricas
from .cliente import Garmin
from .erros import FormatoInesperado

registro = logging.getLogger(__name__)


def converter[T](g: Garmin, funcao: Callable[[dict], T | None], respostas: list[dict]) -> list[T]:
    """Um formato desconhecido vira erro próprio, porque o original traria o valor na mensagem."""
    convertidos, estranhos = [], 0
    for resposta in respostas:
        try:
            convertido = funcao(resposta)
        except (ArithmeticError, AttributeError, LookupError, OSError, TypeError, ValueError):
            estranhos += 1
            continue
        if convertido:
            convertidos.append(convertido)
    # Um registro estranho no meio de outros bons é pulado. Se nenhum serve, o formato mudou.
    if estranhos and not convertidos:
        raise FormatoInesperado
    if estranhos:
        registro.warning("%s: %d registros em formato desconhecido foram pulados", funcao.__name__, estranhos)
        g.pulados += estranhos
    return convertidos


def noites(g: Garmin, de: date, ate: date) -> list[dict]:
    por_dia: dict[date, dict] = {}
    for noite in converter(g, conversao.noite, g.sono(de, ate)):
        # Dois registros no mesmo dia: fica o sono mais longo.
        if (noite["duracao_s"] or 0) >= (por_dia.get(noite["data"], {}).get("duracao_s") or 0):
            por_dia[noite["data"]] = noite
    return list(por_dia.values())


def hrv(g: Garmin, de: date, ate: date) -> list[dict]:
    return list({x["data"]: x for x in converter(g, conversao.hrv, g.hrv(de, ate))}.values())


def fc_repouso(g: Garmin, de: date, ate: date) -> dict[date, int | None]:
    """Inclui os dias que têm resumo, mas não têm a FC."""
    dias = converter(g, conversao.resumo_diario, g.resumos(de, ate))
    return {x["data"]: x["fc_repouso"] for x in dias}


def body_battery(g: Garmin, de: date, ate: date, noites_do_periodo: list[dict]) -> dict[date, int]:
    """O valor ao acordar não vem pronto: é a leitura mais próxima do fim do sono."""
    # Quem acorda perto da meia-noite, ou em outro fuso, pode ter a leitura no relatório vizinho.
    relatorios = g.body_battery(de - timedelta(days=1), ate)
    leituras = [x for lista in converter(g, conversao.leituras_de_body_battery, relatorios) for x in lista]
    niveis = {n["data"]: conversao.body_battery_ao_acordar(leituras, n["fim"]) for n in noites_do_periodo}
    return {dia: nivel for dia, nivel in niveis.items() if nivel is not None}


def resumos(g: Garmin, de: date, ate: date, noites_do_periodo: list[dict]) -> list[dict]:
    fc, bateria = fc_repouso(g, de, ate), body_battery(g, de, ate, noites_do_periodo)
    return [
        {
            "data": dia,
            "origem": conversao.ORIGEM,
            "calculados": ["body_battery_ao_acordar"],
            "fc_repouso": fc.get(dia),
            "body_battery_ao_acordar": bateria.get(dia),
        }
        for dia in sorted(fc.keys() | bateria.keys())
        if fc.get(dia) is not None or dia in bateria
    ]


def atividades(g: Garmin, de: date, ate: date) -> list[dict]:
    """Só corrida e pedal, sem os dados que dependem do arquivo de cada uma."""
    return converter(g, conversao.atividade, g.atividades(de, ate))


def colunas_do_arquivo(modalidade: str, arquivo: fit.Arquivo) -> dict:
    """As mesmas para o arquivo que veio do Garmin e para o que a pessoa enviou."""
    return (
        fit.trechos(modalidade, arquivo.pontos)
        | metricas.colunas(modalidade, arquivo)
        | {
            "percurso": arquivo.percurso or None,
            "zonas_s": arquivo.zonas_s,
            "calculados": ["trecho_m", "trechos", "serie", "deriva_pct"],
        }
    )


def detalhes(g: Garmin, atividade: dict) -> tuple[dict, list[dict], list[dict]]:
    """As colunas que vêm do arquivo FIT, as voltas e as melhores marcas. Um pedido por atividade."""
    arquivo = fit.ler(fit.abrir_zip(g.arquivo(atividade["id_origem"])))
    colunas = colunas_do_arquivo(atividade["modalidade"], arquivo)
    colunas["zonas_s"] = atividade["zonas_s"] or arquivo.zonas_s
    voltas = metricas.voltas(atividade["modalidade"], arquivo)
    return colunas, voltas, marcas.melhores(atividade["modalidade"], arquivo)


def vo2(g: Garmin, de: date, ate: date) -> list[tuple[str, date, float]]:
    return [x for lista in converter(g, conversao.vo2, g.vo2(de, ate)) for x in lista]
