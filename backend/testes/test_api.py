import json
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path

import pytest
from sqlalchemy import delete, func, select, update

from app import datas
from app.ficticios.carregar import carregar
from app.garmin.fit import metros_entre
from app.main import app
from app.modelos import Atividade, Hrv, Mes, Noite, ResumoDiario, Volta


def test_carregar_duas_vezes_nao_duplica(com_dados):
    antes = [
        com_dados.scalar(select(func.count()).select_from(t))
        for t in (Atividade, Noite, Hrv, ResumoDiario, Mes)
    ]
    carregar(com_dados)
    assert [
        com_dados.scalar(select(func.count()).select_from(t))
        for t in (Atividade, Noite, Hrv, ResumoDiario, Mes)
    ] == antes
    assert min(antes) > 0


def test_dados_ficticios_nao_se_misturam_com_reais(sessao):
    sessao.add(Hrv(data=date(2026, 1, 1), origem="garmin"))
    sessao.flush()
    carregar(sessao)
    assert sessao.scalar(select(func.count()).select_from(Hrv)) == 1


def test_hoje(api, com_dados):
    r = api.get("/api/hoje").json()
    assert r["data"] == "2026-12-28"
    assert r["posicao_hrv"] == "dentro"
    dormindo = sum(f["minutos"] for f in r["noite"]["fases"] if f["fase"] != "acordado")
    assert dormindo == r["noite"]["sono_min"] == 444
    assert (r["noite"]["inicio"], r["noite"]["fim"], len(r["dias"])) == ("23:02", "06:38", 14)


def test_faixa_do_hrv_continua_enquanto_a_noite_nao_chega(api, com_dados):
    ultimo = com_dados.get(Hrv, (1, date(2026, 12, 28)))
    faixa = {"minimo": ultimo.faixa_min, "maximo": ultimo.faixa_max}
    # Só o resumo do dia seguinte chegou.
    com_dados.add(ResumoDiario(data=date(2026, 12, 29), origem="ficticio", fc_repouso=50))
    com_dados.flush()
    r = api.get("/api/hoje").json()
    assert (r["data"], r["noite"]["hrv"], r["posicao_hrv"]) == ("2026-12-29", None, None)
    assert r["faixa_hrv"] == faixa
    com_dados.execute(update(Hrv).values(faixa_min=None))
    assert api.get("/api/hoje").json()["faixa_hrv"] is None


def test_dia_sem_registro_vira_lacuna(api, com_dados):
    com_dados.delete(com_dados.get(Noite, (1, date(2026, 12, 20))))
    com_dados.flush()
    dias = {d["data"]: d for d in api.get("/api/hoje").json()["dias"]}
    assert len(dias) == 14
    assert dias["2026-12-20"]["sono_min"] is None


def test_treino_soma_das_modalidades_igual_ao_total(api, com_dados):
    r = api.get("/api/treino").json()
    ultima = r["semanas"][-1]
    assert len(r["semanas"]) == 12
    assert ultima["corrida"]["minutos"] + ultima["pedal"]["minutos"] == r["total_ultima_min"]
    assert r["atividades_sem_fc"] == 0


def test_evolucao_completa_meses_que_faltam(api, com_dados):
    com_dados.delete(com_dados.get(Mes, (1, date(2026, 5, 1))))
    com_dados.flush()
    meses = api.get("/api/evolucao").json()["meses"]
    assert [m["mes"] for m in meses][::11] == ["2026-01-01", "2026-12-01"]
    assert meses[4]["vo2_corrida"] is None


def test_atividades_filtra_e_pagina(api, com_dados):
    r = api.get("/api/atividades", params={"modalidade": "pedal", "limite": 5}).json()
    assert len(r["itens"]) == 5 < r["total"]
    assert {a["modalidade"] for a in r["itens"]} == {"pedal"}
    outra = api.get("/api/atividades", params={"modalidade": "pedal", "limite": 5, "inicio": 5}).json()
    assert not {a["id"] for a in r["itens"]} & {a["id"] for a in outra["itens"]}
    d = api.get(f"/api/atividades/{r['itens'][0]['id']}").json()
    assert sum(d["zonas_min"]) == pytest.approx(d["minutos"], abs=0.1)


def test_percurso_so_no_detalhe_e_com_a_distancia_do_treino(api, com_dados):
    a = api.get("/api/atividades").json()["itens"][0]
    assert "percurso" not in a
    assert "percurso" not in api.get("/api/comparar").json()["a"]
    p = api.get(f"/api/atividades/{a['id']}").json()["percurso"]
    assert p[0] == p[-1]
    metros = sum(metros_entre(x, y) for x, y in pairwise(p))
    assert metros == pytest.approx(a["km"] * 1000, rel=0.01)
    com_dados.execute(update(Atividade).values(percurso=None))
    com_dados.expire_all()
    assert api.get(f"/api/atividades/{a['id']}").json()["percurso"] == []


def test_medidas_curvas_e_voltas_no_detalhe(api, com_dados):
    a = api.get("/api/atividades", params={"modalidade": "corrida"}).json()["itens"][0]
    assert "metricas" not in a
    d = api.get(f"/api/atividades/{a['id']}").json()
    assert 160 < d["metricas"]["cadencia_media"] < 185
    # Corrida sem medidor de potência: vazio, não zero.
    assert d["metricas"]["tss"] is None
    assert (d["serie"]["potencia"], d["serie"]["velocidade_kmh"]) == ([], [])
    assert len(d["serie"]["fc"]) == len(d["serie"]["altitude_m"]) <= 120
    assert [v["numero"] for v in d["voltas"]] == list(range(1, len(d["trechos"]) + 1))
    assert [v["ritmo_s_km"] for v in d["voltas"]] == d["trechos"]
    comparado = api.get("/api/comparar").json()["a"]
    assert comparado["metricas"]["subida_m"] >= 0 and "serie" not in comparado
    pedal = api.get("/api/atividades", params={"modalidade": "pedal"}).json()["itens"][0]
    d = api.get(f"/api/atividades/{pedal['id']}").json()
    assert 70 < d["metricas"]["cadencia_media"] < 100
    assert d["voltas"][0]["ritmo_s_km"] is None and d["voltas"][0]["velocidade_kmh"] > 0


def test_detalhe_sem_o_arquivo_do_relogio(api, com_dados):
    com_dados.execute(update(Atividade).values(metricas=None, serie=None, deriva_pct=None))
    com_dados.execute(delete(Volta))
    com_dados.expire_all()
    a = api.get("/api/atividades").json()["itens"][0]
    d = api.get(f"/api/atividades/{a['id']}").json()
    assert set(d["metricas"].values()) == {None}
    assert (d["serie"], d["voltas"], d["deriva_pct"]) == (None, [], None)


def test_deriva_nao_aparece_em_intervalado(api, com_dados):
    a = api.get("/api/atividades", params={"modalidade": "corrida"}).json()["itens"][0]
    assert api.get(f"/api/atividades/{a['id']}").json()["deriva_pct"] is not None
    r = api.put(f"/api/atividades/{a['id']}/tipo", json={"tipo": "intervalado"})
    assert r.json()["deriva_pct"] is None


def test_calendario(api, com_dados):
    r = api.get("/api/calendario").json()
    assert (r["mes"], len(r["dias"]), r["dias_sem_treino"]) == ("2026-12", 31, 8)
    assert [d["futuro"] for d in r["dias"][27:]] == [False, True, True, True]
    assert sum(len(d["treinos"]) for d in r["dias"]) == r["total_treinos"]


def test_comparar(api, com_dados):
    r = api.get("/api/comparar").json()
    assert r["a"]["data"] > r["b"]["data"]
    mesmo = api.get("/api/comparar", params={"a": r["a"]["id"], "b": r["a"]["id"]}).json()
    assert mesmo["a"] == mesmo["b"]


@pytest.mark.parametrize(
    ("rota", "codigo"),
    [
        ("/api/atividades/999999", 404),
        ("/api/comparar?a=999999", 404),
        ("/api/calendario?mes=2020-01", 404),
        ("/api/calendario?mes=2026-13", 422),
        ("/api/atividades?limite=0", 422),
    ],
)
def test_pedidos_invalidos(api, com_dados, rota, codigo):
    assert api.get(rota).status_code == codigo


def test_tipo_de_treino_corrigido_e_desfeito(api, com_dados):
    lista = api.get("/api/atividades", params={"modalidade": "corrida", "limite": 200}).json()["itens"]
    por_nome = {a["nome"]: api.get(f"/api/atividades/{a['id']}").json() for a in reversed(lista)}
    assert {n: a["tipo"] for n, a in por_nome.items()} == {
        "Longão": "longao",
        "Rodagem leve": "rodagem_leve",
        "Intervalado 6 × 800 m": "intervalado",
    }
    rota = f"/api/atividades/{por_nome['Longão']['id']}"
    r = api.put(f"{rota}/tipo", json={"tipo": "intervalado"}).json()
    assert (r["tipo"], r["tipo_corrigido"]) == ("intervalado", True)
    # Importar de novo não desfaz a correção.
    carregar(com_dados)
    com_dados.expire_all()
    assert api.get(rota).json()["tipo"] == "intervalado"
    assert api.put(f"{rota}/tipo", json={"tipo": "pedal_longo"}).status_code == 422
    assert api.put(f"{rota}/tipo", json={"tipo": "outro"}).status_code == 422
    r = api.put(f"{rota}/tipo", json={"tipo": None}).json()
    assert (r["tipo"], r["tipo_corrigido"]) == ("longao", False)
    assert api.put("/api/atividades/999999/tipo", json={"tipo": None}).status_code == 404


def test_historico_curto_e_sinalizado(api, com_dados):
    comeco = date(2026, 12, 15)
    com_dados.execute(delete(Atividade).where(Atividade.data_local < comeco))
    for tabela in (Noite, Hrv, ResumoDiario):
        com_dados.execute(delete(tabela).where(tabela.data < comeco))
    r = api.get("/api/treino").json()
    assert r["media_anterior_min"] is None and r["diferenca_carga_pct"] is None
    assert r["carga"][-1]["curta"] is not None and r["carga"][-1]["longa"] is None


def test_o_mesmo_indicador_tem_o_mesmo_valor_em_todas_as_telas(api, com_dados):
    hoje = api.get("/api/hoje").json()["ultimo_treino"]
    lista = api.get("/api/atividades").json()["itens"][0]
    dias = {d["data"]: d for d in api.get("/api/calendario").json()["dias"]}
    detalhe = api.get(f"/api/atividades/{hoje['id']}").json()
    assert hoje == lista == next(t for t in dias[hoje["data"]]["treinos"] if t["id"] == hoje["id"])
    assert hoje.items() <= detalhe.items()
    # A carga dos 7 dias da tela Treino é a mesma soma do calendário.
    treino = api.get("/api/treino").json()
    semana = [d["carga"] for d in dias.values() if "2026-12-22" <= d["data"] <= "2026-12-28"]
    assert treino["carga"][-1]["curta"] == pytest.approx(sum(semana) / 7)


def test_noite_pendente_so_com_dados_reais(api, com_dados, monkeypatch):
    r = api.get("/api/hoje").json()
    assert (r["noite_chegou"], r["ultima_noite"]) == (True, "2026-12-28")
    # Com dados do Garmin, a noite de ontem não passa por noite de hoje.
    for tabela in (Noite, Hrv, ResumoDiario, Atividade):
        com_dados.execute(update(tabela).values(origem="garmin"))
    monkeypatch.setattr(datas, "hoje", lambda: date(2026, 12, 29))
    r = api.get("/api/hoje").json()
    assert (r["noite_chegou"], r["data"], r["hoje"]) == (False, "2026-12-28", "2026-12-29")
    monkeypatch.setattr(datas, "hoje", lambda: date(2026, 12, 28))
    assert api.get("/api/hoje").json()["noite_chegou"] is True
    com_dados.execute(delete(Noite).where(Noite.data == date(2026, 12, 28)))
    r = api.get("/api/hoje").json()
    assert (r["data"], r["noite_chegou"], r["ultima_noite"]) == ("2026-12-28", False, "2026-12-27")


def test_calendario_nao_conta_dias_antes_dos_dados(api, com_dados):
    for tabela, dia in ((Noite, Noite.data), (Hrv, Hrv.data), (ResumoDiario, ResumoDiario.data)):
        com_dados.execute(delete(tabela).where(dia < date(2026, 12, 27)))
    com_dados.execute(delete(Atividade).where(Atividade.data_local < date(2026, 12, 27)))
    r = api.get("/api/calendario").json()
    assert r["dias_sem_treino"] == 0
    assert [d["antes_dos_dados"] for d in r["dias"][25:28]] == [True, False, False]


def test_dois_treinos_no_dia_aparecem_e_somam_a_carga(api, com_dados):
    a = com_dados.scalars(select(Atividade).order_by(Atividade.data_local.desc())).first()
    outra = Atividade(origem="ficticio", id_origem="dupla", modalidade="pedal", nome="Volta", carga=30)
    outra.data_local, outra.inicio, outra.duracao_s = a.data_local, a.inicio, 1800
    outra.desvio_utc_min, outra.distancia_m = a.desvio_utc_min, 10_000
    com_dados.add(outra)
    com_dados.flush()
    dia = next(d for d in api.get("/api/calendario").json()["dias"] if d["data"] == f"{a.data_local}")
    assert {t["nome"] for t in dia["treinos"]} == {a.nome, "Volta"}
    assert dia["carga"] == a.carga + 30
    # Gravada depois, mas começou antes: a ordem vem do horário.
    outra.inicio = a.inicio - timedelta(hours=2)
    com_dados.flush()
    assert api.get("/api/hoje").json()["ultimo_treino"]["nome"] == a.nome
    assert [t["nome"] for t in api.get("/api/atividades").json()["itens"][:2]] == [a.nome, "Volta"]
    dia = next(d for d in api.get("/api/calendario").json()["dias"] if d["data"] == f"{a.data_local}")
    assert [t["nome"] for t in dia["treinos"]] == ["Volta", a.nome]
    # O nível combina com o número arredondado que aparece na tela.
    a.carga, outra.carga = 49.8, 49.8
    com_dados.flush()
    dia = next(d for d in api.get("/api/calendario").json()["dias"] if d["data"] == f"{a.data_local}")
    assert (dia["carga"], dia["nivel"]) == (pytest.approx(99.6), 3)
    # Sem carga registrada não é carga zero.
    a.carga = outra.carga = None
    com_dados.flush()
    dia = next(d for d in api.get("/api/calendario").json()["dias"] if d["data"] == f"{a.data_local}")
    assert (dia["carga"], dia["nivel"]) == (None, 0)


def test_treino_mais_novo_que_a_ultima_noite_conta(api, com_dados):
    ultima = com_dados.scalar(select(func.max(Atividade.data_local)))
    for tabela in (Noite, Hrv, ResumoDiario):
        com_dados.execute(delete(tabela).where(tabela.data > ultima - timedelta(days=60)))
    assert api.get("/api/situacao").json()["ultimo_dia"] == f"{ultima}"
    assert api.get("/api/hoje").json()["noite"]["sono_min"] is None


def test_so_com_atividades_as_telas_abrem(api, com_dados):
    for tabela in (Noite, Hrv, ResumoDiario):
        com_dados.execute(delete(tabela))
    ultima = com_dados.scalar(select(func.max(Atividade.data_local)))
    assert api.get("/api/situacao").json() == {
        "origem": "ficticio",
        "ultimo_dia": f"{ultima}",
        "esporte": None,
    }
    for rota in ("hoje", "treino", "evolucao", "atividades", "calendario", "comparar"):
        assert api.get(f"/api/{rota}").status_code == 200, rota


def test_banco_vazio(api):
    assert api.get("/api/situacao").json() == {"origem": None, "ultimo_dia": None, "esporte": None}
    assert api.get("/api/hoje").status_code == 404


def test_contrato_do_frontend_esta_atualizado():
    salvo = Path(__file__).parents[2] / "frontend" / "openapi.json"
    if not salvo.exists():
        pytest.skip("frontend fora desta cópia")
    assert json.loads(salvo.read_text(encoding="utf-8")) == app.openapi(), (
        "Rode npm run tipos:gerar no frontend"
    )
