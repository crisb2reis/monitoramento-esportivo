from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app import datas
from app.config import Config, config
from app.modelos import Atividade, Mes, Noite

TOQUIO = ZoneInfo("Asia/Tokyo")


def treino(dia: date, **extra) -> Atividade:
    campos = {"origem": "ficticio", "id_origem": f"t-{dia}", "modalidade": "corrida", "nome": "Rodagem"}
    return Atividade(data_local=dia, distancia_m=10_000, duracao_s=3000, **campos | extra)


def test_fuso_padrao_e_sao_paulo_e_pode_ser_trocado(monkeypatch):
    monkeypatch.delenv("FUSO_HORARIO", raising=False)
    assert Config(_env_file=None).fuso_horario == ZoneInfo("America/Sao_Paulo")
    monkeypatch.setenv("FUSO_HORARIO", "")
    assert Config(_env_file=None).fuso_horario == ZoneInfo("America/Sao_Paulo")
    monkeypatch.setenv("FUSO_HORARIO", "Europe/Lisbon")
    assert Config(_env_file=None).fuso_horario == ZoneInfo("Europe/Lisbon")
    monkeypatch.setenv("FUSO_HORARIO", "Marte/Olimpo")
    with pytest.raises(ValidationError):
        Config(_env_file=None)


@pytest.mark.parametrize(
    ("instante", "dia"),
    [
        # Em São Paulo, o dia vira às 3h UTC.
        (datetime(2026, 12, 29, 2, 59, tzinfo=UTC), date(2026, 12, 28)),
        (datetime(2026, 12, 29, 3, 0, tzinfo=UTC), date(2026, 12, 29)),
        (datetime(2026, 12, 1, 1, 0, tzinfo=UTC), date(2026, 11, 30)),
        (datetime(2027, 1, 1, 1, 0, tzinfo=UTC), date(2026, 12, 31)),
        (datetime(2028, 3, 1, 1, 0, tzinfo=UTC), date(2028, 2, 29)),
    ],
)
def test_viradas_de_dia_mes_e_ano(monkeypatch, instante, dia):
    monkeypatch.setattr(config, "fuso_horario", ZoneInfo("America/Sao_Paulo"))
    assert datas.dia_local(instante) == dia


def test_hoje_segue_o_fuso_configurado(monkeypatch):
    class Relogio(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2027, 1, 1, 1, 0, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(datas, "datetime", Relogio)
    monkeypatch.setattr(config, "fuso_horario", ZoneInfo("America/Sao_Paulo"))
    assert datas.hoje() == date(2026, 12, 31)
    monkeypatch.setattr(config, "fuso_horario", TOQUIO)
    assert datas.hoje() == date(2027, 1, 1)


def test_treino_em_outro_fuso_fica_no_dia_de_la():
    # 6h de 29/12 em Tóquio ainda é 28/12 em São Paulo.
    instante = datetime(2026, 12, 28, 21, 0, tzinfo=UTC)
    assert datas.dia_local(instante, TOQUIO) == date(2026, 12, 29)
    # Um horário que já é local nunca é convertido.
    assert datas.dia_local(datetime(2026, 12, 29, 0, 5)) == date(2026, 12, 29)


@pytest.mark.parametrize("fuso", ["Pacific/Kiritimati", "Pacific/Pago_Pago"])
def test_data_do_treino_nao_muda_com_os_fusos_do_painel_e_do_banco(api, sessao, monkeypatch, fuso):
    monkeypatch.setattr(config, "fuso_horario", ZoneInfo(fuso))
    sessao.execute(text("SELECT set_config('TimeZone', :fuso, true)"), {"fuso": fuso})
    sessao.add_all([Noite(data=date(2026, 12, 31), origem="ficticio"), treino(date(2026, 12, 31))])
    sessao.flush()
    sessao.expire_all()
    assert api.get("/api/atividades").json()["itens"][0]["data"] == "2026-12-31"
    [ultimo] = [d for d in api.get("/api/calendario").json()["dias"] if d["treinos"]]
    assert ultimo["data"] == "2026-12-31"


def test_sono_fica_na_data_em_que_a_pessoa_acordou(sessao):
    noite = {
        "inicio": datetime(2027, 1, 1, 2, 2, tzinfo=UTC),
        "fim": datetime(2027, 1, 1, 9, 38, tzinfo=UTC),
        "desvio_utc_min": -180,
    }
    sessao.add(Noite(data=date(2027, 1, 1), origem="ficticio", **noite))
    sessao.flush()
    sessao.add(Noite(data=date(2026, 12, 31), origem="ficticio", **noite))
    with pytest.raises(IntegrityError, match="ck_noites_data_em_que_acordou"):
        sessao.flush()


def test_telas_na_virada_do_ano(api, sessao):
    dias = [date(2026, 12, 27), date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 3)]
    sessao.add_all([treino(d) for d in dias])
    sessao.add_all(
        [Noite(data=date(2027, 1, 4), origem="ficticio"), Mes(mes=date(2026, 12, 1), origem="ficticio")]
    )
    sessao.flush()

    semanas = api.get("/api/treino").json()["semanas"]
    assert [(s["inicio"], s["fim"], s["quantidade"]) for s in semanas[-2:]] == [
        ("2026-12-21", "2026-12-27", 1),
        ("2026-12-28", "2027-01-03", 3),
    ]
    c = api.get("/api/calendario").json()
    assert (c["mes"], c["meses"], c["total_treinos"]) == ("2027-01", ["2026-12", "2027-01"], 2)
    meses = [m["mes"] for m in api.get("/api/evolucao").json()["meses"]]
    assert (meses[0], meses[-2:]) == ("2026-02-01", ["2026-12-01", "2027-01-01"])
    assert api.get("/api/hoje").json()["dias"][0]["data"] == "2026-12-22"
