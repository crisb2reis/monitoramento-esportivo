"""Mostra quais dados o Garmin entrega para a sua conta, sem mostrar nem guardar nenhum valor.

docker compose exec backend python -m app.garmin.campos
"""

import sys
from collections.abc import Callable, Iterator
from datetime import date, timedelta

from sqlalchemy.orm import Session

from ..banco import identificar, motor
from ..chave import chave_salva, unica_conectada
from ..cofre import CofreFechado
from ..datas import hoje as dia_de_hoje
from . import conversao, leitura, metricas
from .cliente import Garmin, abrir
from .conversao import FASES
from .erros import ConsultaRecusada, ErroDoGarmin, FormatoInesperado, GarminIndisponivel
from .fit import ArquivoInvalido

DIAS = 28
ESPORTES = (("corrida", "Corrida"), ("pedal", "Pedal"))
COLUNAS_DA_ATIVIDADE = (
    ("distancia_m", "distância"),
    ("fc_media", "FC média"),
    ("potencia_media", "potência média"),
    ("carga", "carga"),
    ("zonas_s", "tempo nas zonas"),
)


def situacao(valores: list) -> str:
    """Dos dias ou atividades com registro. Um dia em que o relógio não foi usado não conta como falha."""
    com_dado = sum(v is not None for v in valores)
    if not com_dado:
        return "ausente"
    return "encontrado" if com_dado == len(valores) else "parcial"


def consultar[T](consulta: Callable[[], T]) -> tuple[T | None, str | None]:
    """O resultado ou o motivo da falha. Chave recusada e limite de uso param tudo."""
    try:
        return consulta(), None
    except (ConsultaRecusada, GarminIndisponivel, FormatoInesperado, ArquivoInvalido) as erro:
        return None, f"falhou: {erro}"


def coluna(linhas: list[dict], nome: str) -> str:
    return situacao([x.get(nome) for x in linhas])


def conferir(g: Garmin, hoje: date) -> Iterator[tuple[str, str]]:
    """Pares de dado e situação. Uma consulta que falha não impede as demais nem vira "ausente"."""
    de = hoje - timedelta(days=DIAS - 1)

    noites, falha = consultar(lambda: leitura.noites(g, de, hoje))
    if falha:
        yield "Sono", falha
    else:
        yield "Sono: duração", coluna(noites, "duracao_s")
        yield "Sono: horários", coluna(noites, "fim")
        yield "Sono: pontuação", coluna(noites, "pontuacao")
        for fase in FASES:
            totais = [
                next((f["segundos"] for f in n["fases"] or [] if f["fase"] == fase), None) for n in noites
            ]
            yield f"Sono: total em {fase}", situacao(totais)

    # Uma lista por noite, para contar também as que vieram sem a média.
    hrv, falha = consultar(lambda: leitura.converter(g, lambda r: [conversao.hrv(r)], g.hrv(de, hoje)))
    if falha:
        yield "HRV", falha
    else:
        yield "HRV: média da noite", situacao([noite for [noite] in hrv])
        yield "HRV: faixa pessoal", coluna([noite for [noite] in hrv if noite], "faixa_min")

    fc, falha = consultar(lambda: leitura.fc_repouso(g, de, hoje))
    yield "FC de repouso", falha or situacao(list(fc.values()))

    if noites is None:
        yield "Body Battery ao acordar", "não conferido, porque depende do sono"
    else:
        bateria, falha = consultar(lambda: leitura.body_battery(g, de, hoje, noites))
        yield "Body Battery ao acordar", falha or situacao([bateria.get(n["data"]) for n in noites])

    vo2, falha = consultar(lambda: leitura.vo2(g, de, hoje))
    if falha:
        yield "VO2 máx.", falha
    else:
        for esporte, nome in ESPORTES:
            yield f"{nome}: VO2 máx.", situacao([v for tipo, _, v in vo2 if tipo == esporte])

    atividades, falha = consultar(lambda: leitura.atividades(g, de, hoje))
    if falha:
        yield "Atividades", falha
    else:
        for esporte, nome in ESPORTES:
            yield from conferir_atividades(g, nome, [a for a in atividades if a["modalidade"] == esporte])

    # Quanto histórico existe: basta saber se há algo perto de um ano atrás.
    antes = hoje - timedelta(days=365)
    mes = (antes - timedelta(days=DIAS - 1), antes)
    for nome, consulta in (("sono", leitura.noites), ("atividades", leitura.atividades)):
        antigos, falha = consultar(lambda c=consulta: c(g, *mes))
        yield f"Histórico de {nome}, um ano atrás", falha or ("encontrado" if antigos else "ausente")


def conferir_atividades(g: Garmin, nome: str, lista: list[dict]) -> Iterator[tuple[str, str]]:
    if not lista:
        yield nome, f"sem atividade nos últimos {DIAS} dias"
        return
    for campo, titulo in COLUNAS_DA_ATIVIDADE:
        yield f"{nome}: {titulo}", coluna(lista, campo)
    detalhes, falha = consultar(lambda: leitura.detalhes(g, lista[0]))
    if falha:
        yield f"{nome}: arquivo da última atividade", falha
        return
    colunas, voltas, marcas = detalhes
    serie = "ritmo por km" if lista[0]["modalidade"] == "corrida" else "potência por trecho"
    yield f"{nome}: voltas da última atividade", situacao([voltas or None])
    yield f"{nome}: zonas da última atividade, com o arquivo", situacao([colunas["zonas_s"]])
    yield f"{nome}: {serie} da última atividade", situacao([colunas["trechos"]])
    yield f"{nome}: percurso da última atividade", situacao([colunas["percurso"]])
    for medida in metricas.NOMES:
        yield f"{nome}: {medida} da última atividade", situacao([(colunas["metricas"] or {}).get(medida)])
    for curva in metricas.CURVAS:
        yield f"{nome}: curva de {curva} da última atividade", situacao([(colunas["serie"] or {}).get(curva)])
    yield f"{nome}: deriva_pct da última atividade", situacao([colunas["deriva_pct"]])
    yield f"{nome}: melhores marcas da última atividade", situacao([marcas or None])


def principal() -> int:
    try:
        with Session(motor) as s:
            conta = unica_conectada(s)
            identificar(s, conta)
            chave = chave_salva(s) if conta else None
            if chave is None:
                print("Garmin desconectado. Cadastre a sua chave na tela Garmin do painel.")
                return 0
            s.commit()
            print("Consultando o Garmin. Leva cerca de um minuto.")
            with abrir(s, chave) as g:
                for nome, estado in conferir(g, dia_de_hoje()):
                    print(f"{nome}: {estado}", flush=True)
    except (CofreFechado, ErroDoGarmin) as erro:
        print(f"Parou antes do fim: {erro}.", file=sys.stderr)
        return 1
    print("\nNenhum valor foi mostrado ou guardado. Pode copiar esta lista e enviar.")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
