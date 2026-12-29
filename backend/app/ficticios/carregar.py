"""Grava os dados fictícios no banco. Pode rodar quantas vezes quiser, sem duplicar."""

import json
from datetime import date, datetime, time, timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..banco import motor
from ..modelos import Atividade, Dia, Mes

ORIGEM = "ficticio"


def seg(minutos: float) -> int:
    return round(minutos * 60)


def carregar(s: Session) -> None:
    outros = select(func.count()).select_from(Dia).where(Dia.origem != ORIGEM)
    if s.scalar(outros):
        print("O banco já tem dados reais. Nada foi alterado.")
        return
    d = json.loads(Path(__file__).with_name("dados.json").read_text(encoding="utf-8"))
    hoje = date.fromisoformat(d["hoje"])
    noite = d["ultimaNoite"]
    completar = {
        "sono_inicio": datetime.combine(
            hoje - timedelta(days=1), time.fromisoformat(noite["inicio"].zfill(5))
        ),
        "sono_fim": datetime.combine(hoje, time.fromisoformat(noite["fim"].zfill(5))),
        "fases": [{"fase": f["fase"], "segundos": seg(f["minutos"])} for f in noite["fases"]],
        "body_battery_ao_acordar": d["bodyBatteryAoAcordar"],
    }
    vazio = dict.fromkeys(completar)
    dias = []
    for x in d["dias"]:
        data = date.fromisoformat(x["data"])
        dias.append(
            {
                "data": data,
                "origem": ORIGEM,
                "sono_s": seg(x["sonoMin"]),
                "pontuacao_sono": x["pontuacaoSono"],
                "hrv_ms": x["hrv"],
                "hrv_faixa_min": d["faixaHrv"][0],
                "hrv_faixa_max": d["faixaHrv"][1],
                "fc_repouso": x["fcRepouso"],
                **(completar if data == hoje else vazio),
            }
        )
    meses = [
        {
            "mes": date.fromisoformat(m["mes"] + "-01"),
            "origem": ORIGEM,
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
        }
        for a in d["atividades"]
    ]
    for tabela, linhas, chave in (
        (Dia, dias, ["data"]),
        (Mes, meses, ["mes"]),
        (Atividade, atividades, ["origem", "id_origem"]),
    ):
        comando = insert(tabela).values(linhas)
        novos = {c: comando.excluded[c] for c in linhas[0] if c not in chave}
        s.execute(comando.on_conflict_do_update(index_elements=chave, set_=novos))
    s.commit()
    print(f"Dados fictícios prontos: {len(dias)} dias e {len(atividades)} atividades.")


if __name__ == "__main__":
    with Session(motor) as sessao:
        carregar(sessao)
