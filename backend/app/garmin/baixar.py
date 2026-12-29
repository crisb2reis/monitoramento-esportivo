"""Usa a chave cadastrada na tela Garmin e guarda as respostas originais em dados-garmin/, fora do git.

uv run python -m app.garmin.baixar --testar   só confere a conexão
uv run python -m app.garmin.baixar            baixa os últimos 28 dias
"""

import json
import sys
from datetime import timedelta
from pathlib import Path

import requests
from garmin_personal_api import GarminPersonalApiError, HttpError
from sqlalchemy.orm import Session

from ..banco import identificar, motor
from ..chave import chave_salva, registrar_resposta, unica_conectada
from ..cofre import CofreFechado
from ..datas import hoje as dia_de_hoje
from .conexao import conectar, conferir, explicar
from .erros import ChaveRecusada

DIAS = 28
PASTA = Path(__file__).parents[2] / "dados-garmin"


def baixar(chave: str, so_testar: bool) -> int:
    hoje = dia_de_hoje()
    de = hoje - timedelta(days=DIAS - 1)
    falhas = 0
    with conectar(chave) as g:
        conferir(g)
        print("Conexão com o Garmin funcionando.")
        if so_testar:
            return 0
        PASTA.mkdir(mode=0o700, exist_ok=True)
        consultas = {
            "atividades": lambda: g.search_activities(start_date=de, end_date=hoje, limit=100),
            "sono": lambda: g.get_daily_sleep_summaries(de, hoje),
            "ultima-noite": lambda: g.get_daily_sleep(hoje),
            "hrv": lambda: g.get_daily_hrv_summaries(de, hoje),
            "body-battery": lambda: g.get_daily_body_battery(de, hoje),
            "resumos-diarios": lambda: g.get_daily_summaries(de, hoje),
            "vo2-max": lambda: g.get_daily_vo2_max(de, hoje),
            "zonas-cardiacas": g.get_heart_rate_zones,
        }
        # Uma por vez, para respeitar o limite de uso. Uma falha não impede as demais.
        for nome, consultar in consultas.items():
            try:
                dados = consultar()
            except HttpError as erro:
                falhas += 1
                print(f"{nome}: {explicar(erro)}", file=sys.stderr)
                continue
            (PASTA / f"{nome}.json").write_text(
                json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(f"{nome}: salvo")
    return 1 if falhas else 0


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
            try:
                resultado = baixar(chave, so_testar="--testar" in sys.argv[1:])
            except ChaveRecusada:
                registrar_resposta(s, chave, recusada=True)
                raise
            registrar_resposta(s, chave, recusada=False)
            return resultado
    except (CofreFechado, ChaveRecusada) as erro:
        print(f"Não deu certo: {erro}.", file=sys.stderr)
    except HttpError as erro:
        print(f"Não deu certo: {explicar(erro)}.", file=sys.stderr)
    except (GarminPersonalApiError, requests.RequestException) as erro:
        print(f"Não deu para falar com o Garmin ({type(erro).__name__}).", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(principal())
