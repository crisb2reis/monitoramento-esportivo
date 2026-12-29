"""Provas e metas anuais."""

from datetime import date, timedelta

import pytest

from app import calculos, datas
from app.gravacao import gravar
from app.modelos import Atividade, Marca, Noite

HOJE = date(2026, 12, 10)
PROVA = {
    "nome": " Meia da cidade 🏃‍♀️ ",
    "data": "2027-01-24",
    "distancia_m": 21_100,
    "tempo_desejado_s": 6300,
}
CORRIDA = {"ano": 2026, "medida": "distancia_corrida", "alvo": 100_000}
SONO = {"ano": 2026, "medida": "noites_de_sono", "alvo": 3, "sono_minimo_s": 25_200}


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setattr(datas, "hoje", lambda: HOJE)


def correr(s, dia: date, dez_km: int | None = None, km=12, minutos=60, modalidade="corrida") -> int:
    a = Atividade(origem="garmin", id_origem=f"{modalidade}{dia}", modalidade=modalidade, nome="Treino")
    a.data_local, a.duracao_s, a.distancia_m = dia, minutos * 60, km * 1000
    s.add(a)
    s.flush()
    if dez_km:
        gravar(s, Marca, [{"atividade_id": a.id, "medida": "tempo", "referencia": 10_000, "valor": dez_km}])
    return a.id


def ver(api) -> dict:
    return api.get("/api/metas").json()


def test_riegel():
    assert calculos.riegel(3000, 10_000, 10_000) == 3000
    # 50 min nos 10 km dão perto de 1 h 50 min 20 s na meia maratona.
    assert calculos.riegel(3000, 10_000, 21_097) == 6619


def test_sem_cadastro(api):
    vazio = {"ano": 2026, "provas": [], "metas": [], "base": None, "meses": [], "longoes": []}
    assert ver(api) == vazio


def test_prova_com_estimativa_grafico_e_longoes(api, sessao):
    correr(sessao, date(2026, 10, 5), 2900)
    correr(sessao, date(2026, 12, 1), 3100)
    melhor = correr(sessao, date(2026, 12, 5), 3000)
    antigo = correr(sessao, HOJE - timedelta(weeks=8), km=20, minutos=120)
    longao = correr(sessao, HOJE - timedelta(weeks=8) + timedelta(days=1), km=18, minutos=100)
    assert api.post("/api/metas/provas", json=PROVA).status_code == 204
    r = ver(api)
    p = r["provas"][0]
    assert (p["nome"], p["dias_restantes"], p["ritmo_s_km"]) == ("Meia da cidade 🏃‍♀️", 45, 299)
    assert r["base"] == {"atividade_id": melhor, "data": "2026-12-05", "tempo_10km_s": 3000}
    assert p["estimativa_s"] == calculos.riegel(3000, 10_000, 21_100)
    assert p["diferenca_s"] == p["estimativa_s"] - 6300
    assert [m["mes"] for m in r["meses"]][::11] == ["2026-01-01", "2026-12-01"]
    assert [m["mes"] for m in r["meses"] if m["estimativa_s"]] == ["2026-10-01", "2026-12-01"]
    ids = [x["id"] for x in r["longoes"]]
    assert longao in ids and antigo not in ids


def test_sem_10_km_recente_nao_ha_estimativa(api, sessao):
    api.post("/api/metas/provas", json=PROVA)
    correr(sessao, date(2026, 10, 31), 3000)
    r = ver(api)
    assert (r["base"], r["provas"][0]["estimativa_s"], r["provas"][0]["diferenca_s"]) == (None, None, None)
    correr(sessao, date(2026, 11, 1), 3000)
    assert ver(api)["provas"][0]["estimativa_s"] is not None


def test_provas_da_mais_proxima_para_a_mais_distante_e_as_passadas_no_fim(api, sessao, monkeypatch):
    for dias, nome in ((60, "longe"), (0, "hoje"), (5, "perto"), (20, "meio")):
        api.post("/api/metas/provas", json=PROVA | {"nome": nome, "data": f"{HOJE + timedelta(days=dias)}"})
    correr(sessao, HOJE, 3000)
    assert [p["nome"] for p in ver(api)["provas"]] == ["hoje", "perto", "meio", "longe"]
    monkeypatch.setattr(datas, "hoje", lambda: HOJE + timedelta(days=10))
    provas = ver(api)["provas"]
    assert [p["nome"] for p in provas] == ["meio", "longe", "perto", "hoje"]
    assert (provas[2]["dias_restantes"], provas[2]["estimativa_s"]) == (-5, None)
    # Dá para corrigir o nome de uma prova que passou, mas não mudar para outro dia passado.
    rota = f"/api/metas/provas/{provas[2]['id']}"
    assert api.put(rota, json=PROVA | {"nome": "novo", "data": provas[2]["data"]}).status_code == 204
    assert api.put(rota, json=PROVA | {"data": provas[3]["data"]}).status_code == 422


@pytest.mark.parametrize(
    ("campos", "campo"),
    [
        ({"nome": "  "}, "nome"),
        ({"nome": "x" * 81}, "nome"),
        ({"nome": "a\u0000b"}, "nome"),
        ({"nome": "\u200b"}, "nome"),
        ({"data": "2026-12-09"}, "data"),
        ({"data": "2040-01-01"}, "data"),
        ({"distancia_m": 0}, "distancia"),
        ({"distancia_m": -5}, "distancia"),
        ({"distancia_m": 600_000, "tempo_desejado_s": 600_000}, "distancia"),
        ({"tempo_desejado_s": 0}, "tempo"),
        ({"tempo_desejado_s": 1000}, "tempo"),
        ({"tempo_desejado_s": 10**9}, "tempo"),
        ({"tempo_desejado_s": 10**400}, "tempo"),
    ],
)
def test_prova_invalida_explica_o_campo(api, campos, campo):
    r = api.post("/api/metas/provas", json=PROVA | campos)
    assert (r.status_code, list(r.json()["detail"])) == (422, [campo])
    assert ver(api)["provas"] == []


def test_metas_somam_o_ano_e_mudam_de_estado(api, sessao, monkeypatch):
    correr(sessao, date(2025, 12, 31), km=50)
    correr(sessao, date(2026, 1, 1), km=60)
    correr(sessao, date(2026, 5, 1), km=39)
    correr(sessao, date(2026, 5, 2), km=70, modalidade="pedal")
    noites = ((1, 25_200), (2, 25_199), (3, 30_000), (4, None))
    sessao.add_all(Noite(data=date(2026, 3, d), duracao_s=s, origem="garmin") for d, s in noites)
    sessao.flush()
    pedalar = CORRIDA | {"medida": "distancia_pedal", "alvo": 70_000}
    for m in (CORRIDA, SONO, CORRIDA | {"ano": 2027}, pedalar):
        assert api.post("/api/metas/anuais", json=m).status_code == 204
    futura, corrida, sono, pedal = ver(api)["metas"]
    campos = ("realizado", "falta", "percentual", "estado")
    assert [corrida[c] for c in campos] == [99_000, 1000, 99, "em_andamento"]
    assert [sono[c] for c in campos] == [2, 1, 66, "em_andamento"]
    assert [pedal[c] for c in campos] == [70_000, 0, 100, "atingida"]
    assert [futura[c] for c in campos] == [0, 100_000, 0, "futura"]
    monkeypatch.setattr(datas, "hoje", lambda: date(2027, 1, 1))
    assert [m["estado"] for m in ver(api)["metas"]] == ["em_andamento", "encerrada", "encerrada", "atingida"]


@pytest.mark.parametrize(
    ("campos", "campo"),
    [
        (CORRIDA | {"ano": 2025}, "ano"),
        (CORRIDA | {"ano": 2028}, "ano"),
        (CORRIDA | {"alvo": 999}, "alvo"),
        (SONO | {"alvo": 367}, "alvo"),
        (SONO | {"sono_minimo_s": None}, "sono_minimo"),
        (SONO | {"sono_minimo_s": 60}, "sono_minimo"),
    ],
)
def test_meta_invalida_explica_o_campo(api, campos, campo):
    r = api.post("/api/metas/anuais", json=campos)
    assert (r.status_code, list(r.json()["detail"])) == (422, [campo])


def test_meta_repetida_editada_e_excluida(api):
    api.post("/api/metas/anuais", json=CORRIDA)
    api.post("/api/metas/anuais", json=SONO)
    r = api.post("/api/metas/anuais", json=CORRIDA)
    assert (r.status_code, list(r.json()["detail"])) == (409, ["medida"])
    corrida, sono = ver(api)["metas"]
    # Trocar a medida limpa o mínimo de sono.
    troca = SONO | {"medida": "distancia_pedal", "alvo": 5000}
    assert api.put(f"/api/metas/anuais/{sono['id']}", json=troca).status_code == 204
    assert ver(api)["metas"][1]["sono_minimo_s"] is None
    assert api.put(f"/api/metas/anuais/{sono['id']}", json=CORRIDA).status_code == 409
    assert api.delete(f"/api/metas/anuais/{corrida['id']}").status_code == 204
    assert api.delete(f"/api/metas/anuais/{corrida['id']}").status_code == 404
    assert len(ver(api)["metas"]) == 1


def test_prova_excluida(api):
    api.post("/api/metas/provas", json=PROVA)
    id_ = ver(api)["provas"][0]["id"]
    assert api.delete(f"/api/metas/provas/{id_}").status_code == 204
    assert ver(api)["provas"] == []
    assert api.put(f"/api/metas/provas/{id_}", json=PROVA).status_code == 404
