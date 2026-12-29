"""Enche um banco próprio com 5 anos de dados inventados, para medir a velocidade do painel.

DATABASE_URL=postgresql+psycopg://painel:painel-local@localhost:5434/painel_medida python -m medicoes.volume
"""

import random
from datetime import UTC, date, datetime, time, timedelta

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import datas
from app.banco import identificar, motor
from app.conta import cifra
from app.ficticios.carregar import CURVA, percurso
from app.garmin.conversao import ORIGEM
from app.garmin.metricas import CURVAS, NOMES, PONTOS_DA_SERIE
from app.gravacao import gravar
from app.modelos import Atividade, Hrv, Marca, Mes, Meta, Noite, Prova, ResumoDiario, Usuario, Volta

DIAS = 5 * 365 + 1
TREINOS = 2000
SENHA = "senha-de-medida-123"
FASES = [("leve", 60), ("profundo", 45), ("leve", 40), ("rem", 25), ("acordado", 5)]


def treinos(hoje: date) -> list[dict]:
    """Sempre os mesmos para o mesmo dia, para a sincronização de mentira devolver os que já estão salvos."""
    r = random.Random(1)
    linhas = []
    for n in range(TREINOS):
        dia = hoje - timedelta(days=n * DIAS // TREINOS)
        corrida = r.random() < 0.6
        minutos = r.choice([40, 50, 60, 75, 110] if corrida else [60, 90, 120, 180])
        segundos = minutos * 60 + r.randrange(60)
        partes = [r.random() * p for p in (2, 5, 3, 1, 0.5)]
        linhas.append(
            {
                "origem": ORIGEM,
                "id_origem": str(n + 1),
                "inicio": datetime.combine(dia, time(9, n % 60), UTC),
                "desvio_utc_min": -180,
                "data_local": dia,
                "modalidade": "corrida" if corrida else "pedal",
                "nome": "Treino inventado",
                "distancia_m": round(segundos * (r.uniform(2.7, 3.4) if corrida else r.uniform(7, 9))),
                "duracao_s": segundos,
                "fc_media": r.randrange(125, 165),
                "carga": round(r.uniform(30, 220), 1),
                "potencia_media": None if corrida else r.randrange(150, 230),
                "zonas_s": [round(segundos * p / sum(partes)) for p in partes],
            }
        )
    return linhas


def encher() -> None:
    if not (motor.url.database or "").endswith("_medida"):
        raise SystemExit("Use um banco terminado em _medida. Ele é apagado a cada medição.")
    alembic = Config("alembic.ini")
    command.downgrade(alembic, "base")
    command.upgrade(alembic, "head")
    hoje, r = datas.hoje(), random.Random(2)
    dias = [hoje - timedelta(days=i) for i in range(DIAS)]
    atividades = treinos(hoje)
    for a in atividades:
        trecho = 1000 if a["modalidade"] == "corrida" else 5000
        ritmo = a["duracao_s"] / a["distancia_m"] * trecho
        a |= {"trecho_m": trecho, "arquivo_lido_em": datetime.now(UTC)}
        a["percurso"] = percurso(a["id_origem"], a["distancia_m"])
        # No tamanho máximo, com números quaisquer
        a["metricas"] = {nome: r.randrange(1, 200) for nome in NOMES}
        a["serie"] = {c: [r.randrange(80, 180) for _ in range(PONTOS_DA_SERIE)] for c in CURVAS}
        a["serie"]["passo_s"] = 60
        a["deriva_pct"] = 3.0
        a["trechos"] = [round(ritmo * r.uniform(0.95, 1.05)) for _ in range(a["distancia_m"] // trecho)]
    with Session(motor) as s:
        s.add(Usuario(id=1, nome="medida", senha_hash=cifra.hash(SENHA)))
        s.commit()
        identificar(s, 1)
        gravar(
            s,
            Noite,
            [
                {
                    "data": d,
                    "origem": ORIGEM,
                    "duracao_s": r.randrange(19_000, 31_000),
                    "pontuacao": r.randrange(50, 95),
                    "inicio": datetime.combine(d, time(2), UTC),
                    "fim": datetime.combine(d, time(9, 30), UTC),
                    "desvio_utc_min": -180,
                    "fases": [{"fase": f, "segundos": m * 60} for f, m in FASES * 4],
                }
                for d in dias
            ],
        )
        gravar(
            s,
            Hrv,
            [
                {
                    "data": d,
                    "origem": ORIGEM,
                    "media_ms": r.randrange(45, 75),
                    "faixa_min": 52,
                    "faixa_max": 68,
                }
                for d in dias
            ],
        )
        gravar(
            s,
            ResumoDiario,
            [{"data": d, "origem": ORIGEM, "fc_repouso": r.randrange(44, 56)} for d in dias],
        )
        meses = sorted({d.replace(day=1) for d in dias})
        gravar(s, Mes, [{"mes": m, "origem": ORIGEM, "vo2_corrida": 50.0, "vo2_pedal": 53.0} for m in meses])
        gravar(s, Atividade, atividades)
        voltas, marcas = [], []
        for a in s.query(Atividade):
            voltas += [
                {"atividade_id": a.id, "numero": i, "distancia_m": a.trecho_m, "duracao_s": t}
                for i, t in enumerate(a.trechos, 1)
            ]
            if a.modalidade == "corrida":
                ritmo = a.duracao_s / a.distancia_m
                valores = {m: round(m * ritmo) for m in (1000, 5000, 10_000, 15_000) if m <= a.distancia_m}
            else:
                valores = {t: round(a.potencia_media * f) for t, f in CURVA.items()}
            medida = "tempo" if a.modalidade == "corrida" else "potencia"
            marcas += [
                {"atividade_id": a.id, "medida": medida, "referencia": k, "valor": v}
                for k, v in valores.items()
            ]
        gravar(s, Volta, voltas)
        gravar(s, Marca, marcas)
        prova = {"distancia_m": 21_100, "tempo_desejado_s": 6300}
        s.add_all(Prova(nome=f"Prova {i}", data=hoje + timedelta(days=30 * i), **prova) for i in range(1, 6))
        for ano in range(hoje.year - 4, hoje.year + 1):
            s.add(Meta(ano=ano, medida="distancia_corrida", alvo=1_500_000))
            s.add(Meta(ano=ano, medida="noites_de_sono", alvo=250, sono_minimo_s=25_200))
        s.commit()
    # Em uso, o PostgreSQL faz isto sozinho depois de cada carga grande.
    with motor.begin() as c:
        c.execute(text("ANALYZE"))
    print(f"{len(dias)} dias, {len(atividades)} atividades, {len(voltas)} voltas e {len(marcas)} marcas.")


if __name__ == "__main__":
    encher()
