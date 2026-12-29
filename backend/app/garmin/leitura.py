"""Dados de um período já no formato do banco. Um dia sem dado simplesmente não aparece."""

from datetime import date, timedelta

from . import conversao, fit
from .cliente import Garmin


def noites(g: Garmin, de: date, ate: date) -> list[dict]:
    por_dia: dict[date, dict] = {}
    for resposta in g.sono(de, ate):
        noite = conversao.noite(resposta)
        # Dois registros no mesmo dia: fica o sono mais longo.
        if noite and (noite["duracao_s"] or 0) >= (por_dia.get(noite["data"], {}).get("duracao_s") or 0):
            por_dia[noite["data"]] = noite
    return list(por_dia.values())


def hrv(g: Garmin, de: date, ate: date) -> list[dict]:
    return list({x["data"]: x for r in g.hrv(de, ate) if (x := conversao.hrv(r))}.values())


def resumos(g: Garmin, de: date, ate: date, noites_do_periodo: list[dict]) -> list[dict]:
    """O Body Battery ao acordar não vem pronto: é a leitura mais próxima do fim do sono."""
    # Quem acorda perto da meia-noite, ou em outro fuso, pode ter a leitura no relatório vizinho.
    relatorios = g.body_battery(de - timedelta(days=1), ate)
    leituras = [x for r in relatorios for x in conversao.leituras_de_body_battery(r)]
    acordou = {n["data"]: n["fim"] for n in noites_do_periodo}
    por_dia = {x["data"]: x for r in g.resumos(de, ate) if (x := conversao.resumo_diario(r))}
    linhas = []
    for dia in sorted(por_dia.keys() | acordou.keys()):
        nivel = conversao.body_battery_ao_acordar(leituras, acordou.get(dia))
        fc = por_dia.get(dia, {}).get("fc_repouso")
        if fc is not None or nivel is not None:
            linhas.append(
                {
                    "data": dia,
                    "origem": conversao.ORIGEM,
                    "calculados": ["body_battery_ao_acordar"],
                    "fc_repouso": fc,
                    "body_battery_ao_acordar": nivel,
                }
            )
    return linhas


def atividades(g: Garmin, de: date, ate: date) -> list[dict]:
    """Só corrida e pedal, sem os dados que dependem do arquivo de cada uma."""
    return [x for r in g.atividades(de, ate) if (x := conversao.atividade(r))]


def detalhes(g: Garmin, atividade: dict) -> tuple[dict, list[dict]]:
    """As colunas que vêm do arquivo FIT e as voltas. Um pedido por atividade."""
    arquivo = fit.ler(fit.abrir_zip(g.arquivo(atividade["id_origem"])))
    colunas = fit.trechos(atividade["modalidade"], arquivo.pontos)
    colunas["calculados"] = ["trecho_m", "trechos"]
    colunas["zonas_s"] = atividade["zonas_s"] or arquivo.zonas_s
    return colunas, arquivo.voltas


def vo2(g: Garmin, de: date, ate: date) -> list[tuple[str, date, float]]:
    return [x for r in g.vo2(de, ate) for x in conversao.vo2(r)]
