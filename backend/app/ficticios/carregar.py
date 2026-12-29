"""Grava os dados fictícios em cada conta sem dados reais. Pode rodar quantas vezes quiser, sem duplicar."""

import json
import math
import random
from datetime import date, datetime, time, timedelta, timezone
from itertools import accumulate
from pathlib import Path

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from ..banco import identificar, motor
from ..config import config
from ..garmin.fit import Ponto, metros_entre, reduzir
from ..garmin.marcas import melhores_tempos
from ..gravacao import gravar
from ..modelos import Atividade, Hrv, Marca, Mes, Noite, ResumoDiario, Usuario, Volta
from . import medidas

ORIGEM = "ficticio"
DESVIO = -180
SAO_PAULO = timezone(timedelta(minutes=DESVIO))

# Quantas vezes a potência média do pedal cabe em cada duração, em segundos.
CURVA = {5: 3.9, 15: 3.2, 30: 2.6, 60: 2.1, 120: 1.75, 300: 1.42, 600: 1.3, 1200: 1.22, 3600: 1.12}

# Um parque público de Brasília. As voltas em torno dele são inventadas e não seguem as ruas.
CENTRO = (-15.8, -47.91)

IMPORTADAS = (Atividade, Noite, Hrv, ResumoDiario, Mes)


def seg(minutos: float) -> int:
    return round(minutos * 60)


def percurso(id_origem: str, metros: float) -> list[tuple[float, float]]:
    """Uma volta fechada e irregular, com a distância do treino e sempre igual para a mesma atividade."""
    r = random.Random(id_origem)
    ondas = [(n, r.uniform(0.05, 0.3) / n, r.uniform(0, math.tau)) for n in (2, 3, 5)]

    def ponto(i: int, raio: float) -> tuple[float, float]:
        angulo = math.tau * i / 720
        raio *= 1 + sum(altura * math.sin(n * angulo + fase) for n, altura, fase in ondas)
        leste = raio * math.sin(angulo) / math.cos(math.radians(CENTRO[0]))
        return CENTRO[0] + raio * math.cos(angulo), CENTRO[1] + leste

    unidade = [ponto(i, 0.01) for i in range(721)]
    volta = sum(metros_entre(a, b) for a, b in zip(unidade, unidade[1:], strict=False))
    return reduzir([ponto(i, 0.01 * metros / volta) for i in range(721)])


def instante(dia: date, hora: str) -> datetime:
    return datetime.combine(dia, time.fromisoformat(hora.zfill(5)), SAO_PAULO)


def marcar(s: Session) -> None:
    """As melhores marcas dos treinos de exemplo, que não têm um arquivo do relógio."""
    linhas = []
    for a in s.scalars(select(Atividade).where(Atividade.origem == ORIGEM)):
        if a.modalidade == "corrida":
            tempos = [0, *accumulate(a.trechos)]
            pontos = [Ponto(t, km * 1000, None, t) for km, t in enumerate(tempos)]
            valores = melhores_tempos(pontos)
        else:
            media = a.potencia_media or 0
            valores = {t: round(media * f) for t, f in CURVA.items() if media and t <= a.duracao_s}
        medida = "tempo" if a.modalidade == "corrida" else "potencia"
        linhas += [
            {"atividade_id": a.id, "medida": medida, "referencia": r, "valor": v} for r, v in valores.items()
        ]
    gravar(s, Marca, linhas)


def carregar(s: Session) -> bool:
    """Só na conta identificada. Falso quando ela já tem dados reais."""
    if any(s.scalar(select(exists().where(t.origem != ORIGEM))) for t in IMPORTADAS):
        return False
    d = json.loads(Path(__file__).with_name("dados.json").read_text(encoding="utf-8"))
    hoje = date.fromisoformat(d["hoje"])
    ultima = d["ultimaNoite"]
    detalhes = {
        "inicio": instante(hoje - timedelta(days=1), ultima["inicio"]),
        "fim": instante(hoje, ultima["fim"]),
        "desvio_utc_min": DESVIO,
        "fases": [{"fase": f["fase"], "segundos": seg(f["minutos"])} for f in ultima["fases"]],
    }
    noites, hrv, resumos = [], [], []
    for x in d["dias"]:
        data = date.fromisoformat(x["data"])
        comum = {"data": data, "origem": ORIGEM}
        noites.append(
            comum
            | {"duracao_s": seg(x["sonoMin"]), "pontuacao": x["pontuacaoSono"]}
            | (detalhes if data == hoje else dict.fromkeys(detalhes))
        )
        minimo, maximo = d["faixaHrv"]
        hrv.append(comum | {"media_ms": x["hrv"], "faixa_min": minimo, "faixa_max": maximo})
        bateria = d["bodyBatteryAoAcordar"] if data == hoje else None
        resumos.append(comum | {"fc_repouso": x["fcRepouso"], "body_battery_ao_acordar": bateria})
    meses = [
        {
            "mes": date.fromisoformat(m["mes"] + "-01"),
            "origem": ORIGEM,
            "calculados": ["ritmo_leve_s_km", "potencia_20min"],
            "vo2_corrida": m["vo2Corrida"],
            "vo2_pedal": m["vo2Pedal"],
            "ritmo_leve_s_km": m["ritmoLeve"],
            "potencia_20min": m["potencia20"],
        }
        for m in d["meses"]
    ]
    atividades = [
        {
            "origem": ORIGEM,
            "id_origem": a["id"],
            "calculados": ["zonas_s", "trecho_m", "trechos", "serie", "deriva_pct"],
            "inicio": instante(date.fromisoformat(a["data"]), "6:30"),
            "desvio_utc_min": DESVIO,
            "data_local": date.fromisoformat(a["data"]),
            "modalidade": a["modalidade"],
            "nome": a["nome"],
            "distancia_m": round(a["km"] * 1000),
            "duracao_s": seg(a["minutos"]),
            "fc_media": a["fcMedia"],
            "carga": a["carga"],
            "potencia_media": a.get("potencia"),
            "zonas_s": [seg(z) for z in a["zonas"]],
            "trecho_m": a["trechos"]["km"] * 1000,
            "trechos": a["trechos"]["valores"],
            "percurso": percurso(a["id"], a["km"] * 1000),
            **medidas.colunas(a),
        }
        for a in d["atividades"]
    ]
    gravar(s, Noite, noites)
    gravar(s, Hrv, hrv)
    gravar(s, ResumoDiario, resumos)
    gravar(s, Mes, meses)
    gravar(s, Atividade, atividades)
    ids = dict(s.execute(select(Atividade.id_origem, Atividade.id).where(Atividade.origem == ORIGEM)).all())
    gravar(s, Volta, [v | {"atividade_id": ids[a["id"]]} for a in d["atividades"] for v in medidas.voltas(a)])
    marcar(s)
    s.commit()
    return True


def principal() -> None:
    if not config.dados_ficticios:
        return
    with Session(motor) as s:
        contas = s.scalars(select(Usuario.id)).all()
    feitas = 0
    for conta in contas:
        with Session(motor) as s:
            identificar(s, conta)
            feitas += carregar(s)
    print(f"Dados fictícios prontos em {feitas} de {len(contas)} contas. As outras já têm dados reais.")


if __name__ == "__main__":
    principal()
