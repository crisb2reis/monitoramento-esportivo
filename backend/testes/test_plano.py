"""O bloqueio do plano vencido e o limite do plano de um esporte. Os dados fictícios têm corrida e pedal."""

from datetime import date, timedelta

import pytest
from garmin_falso import CORRIDA, PEDAL, treino_fit
from sqlalchemy import func, select
from test_sincronizacao import conta, rodar  # noqa: F401

from app import datas
from app.banco import identificar
from app.main import app
from app.modelos import Assinatura, Atividade, Meta, Prova, TreinoPlanejado

HOJE = date(2026, 12, 28)
OUTRO = {"corrida": "pedal", "pedal": "corrida"}
ENVIO = "/api/atividades/arquivo"
ONTEM = HOJE - timedelta(days=1)


@pytest.fixture(autouse=True)
def dia(monkeypatch):
    monkeypatch.setattr(datas, "hoje", lambda: HOJE)


def assinar(s, plano: str | None, modalidade: str | None = None, **campos) -> None:
    """Como o administrador ou a cobrança: sem conta identificada."""
    identificar(s, None)
    if atual := s.get(Assinatura, 1):
        s.delete(atual)
        s.flush()
    if plano:
        s.add(Assinatura(usuario_id=1, plano=plano, modalidade=modalidade, **campos))
    s.commit()
    identificar(s, 1)
    # Cada pedido de verdade tem a própria sessão do banco. Aqui ela é uma só.
    s.expunge_all()


def modalidades(x) -> set[str]:
    """Todas as modalidades de uma resposta, em qualquer profundidade."""
    if isinstance(x, list):
        return set().union(*map(modalidades, x))
    if isinstance(x, dict):
        dela = {x["modalidade"]} if x.get("modalidade") else set()
        return dela.union(*map(modalidades, x.values()))
    return set()


@pytest.fixture
def cadastros(com_dados):
    com_dados.add_all(
        [
            *(TreinoPlanejado(data=HOJE, modalidade=m, nome=m) for m in OUTRO),
            *(Meta(ano=2026, medida=f"distancia_{m}", alvo=1_000_000) for m in OUTRO),
            Meta(ano=2026, medida="noites_de_sono", alvo=200, sono_minimo_s=25200),
            Prova(nome="Prova inventada", data=date(2027, 3, 1), distancia_m=10_000, tempo_desejado_s=3000),
        ]
    )
    com_dados.commit()
    return com_dados


@pytest.mark.parametrize("esporte", OUTRO)
def test_um_esporte_nao_mostra_nada_do_outro(api, cadastros, esporte):
    outro = OUTRO[esporte]
    do_outro = cadastros.scalars(select(Atividade.id).where(Atividade.modalidade == outro)).first()
    assinar(cadastros, "um_esporte", esporte)
    for tela in ("hoje", "atividades?limite=5000", "calendario", "comparar", "planilha"):
        assert modalidades(api.get(f"/api/{tela}").json()) <= {esporte}, tela
    assert modalidades(api.get("/api/atividades").json()) == {esporte}
    assert modalidades(api.get("/api/planilha").json()) == {esporte}
    assert api.get("/api/situacao").json()["esporte"] == esporte
    assert api.get("/api/atividades", params={"modalidade": outro}).json()["total"] == 0
    assert api.get(f"/api/atividades/{do_outro}").status_code == 404
    assert api.put(f"/api/atividades/{do_outro}/tipo", json={"tipo": None}).status_code == 404

    treino = api.get("/api/treino").json()
    assert sum(x[outro]["minutos"] for x in treino["semanas"]) == 0
    assert sum(x[esporte]["minutos"] for x in treino["semanas"]) > 0
    recordes = api.get("/api/recordes").json()
    tem = {
        "corrida": any(x["atual"] for x in recordes["corrida"]),
        "pedal": any(x["atual"] for x in recordes["potencia"]),
    }
    assert tem == {esporte: True, outro: False}
    campos = {"corrida": ("vo2_corrida", "ritmo_leve_s_km"), "pedal": ("vo2_pedal", "potencia_20min")}
    meses = api.get("/api/evolucao").json()["meses"]
    assert all(m[c] is None for m in meses for c in campos[outro])
    assert all(any(m[c] is not None for m in meses) for c in campos[esporte])
    metas = api.get("/api/metas").json()
    assert {m["medida"] for m in metas["metas"]} == {f"distancia_{esporte}", "noites_de_sono"}
    assert len(metas["provas"]) == (1 if esporte == "corrida" else 0)


@pytest.mark.parametrize("plano", ["teste", "dois_esportes", "dois_esportes_anual", None])
def test_os_outros_planos_e_a_conta_sem_plano_mostram_os_dois(api, cadastros, plano):
    assinar(cadastros, plano)
    assert api.get("/api/situacao").json()["esporte"] is None
    for tela in ("atividades?limite=5000", "planilha"):
        assert modalidades(api.get(f"/api/{tela}").json()) == set(OUTRO)
    assert len(api.get("/api/metas").json()["metas"]) == 3


def test_mudar_de_plano_vale_na_hora_e_nao_perde_nada(api, cadastros):
    def total():
        return api.get("/api/atividades").json()["total"]

    todas = total()
    assinar(cadastros, "um_esporte", "corrida")
    corridas = total()
    # Excluir a planilha inteira só alcança o que a tela mostra.
    assert api.delete("/api/planilha").status_code == 204
    exportadas = api.get("/api/dados").json()["tabelas"]["treinos_planejados"]["linhas"]
    assert modalidades(exportadas) == {"pedal"}
    assinar(cadastros, "um_esporte", "pedal")
    assert total() == todas - corridas
    assinar(cadastros, "dois_esportes")
    assert total() == todas
    assert modalidades(api.get("/api/planilha").json()) == {"pedal"}


@pytest.mark.parametrize("esporte", OUTRO)
def test_cadastro_do_outro_esporte_e_recusado_com_explicacao(api, sessao, esporte):
    outro = OUTRO[esporte]
    assinar(sessao, "um_esporte", esporte)
    motivo = f"O seu plano inclui só {'a corrida' if esporte == 'corrida' else 'o pedal'}"

    def treino(m):
        return {"data": "2026-12-28", "modalidade": m, "nome": "Treino"}

    r = api.post("/api/planilha/treinos", json=treino(outro))
    assert (r.status_code, r.json()["detail"]) == (422, {"modalidade": motivo})
    assert api.post("/api/planilha/treinos", json=treino(esporte)).status_code == 204
    assert api.post("/api/planilha/importar", json={"treinos": [treino(outro)]}).status_code == 422

    csv = "Data;Modalidade\n29/12/2026;corrida\n30/12/2026;pedal\n"
    lido = api.post("/api/planilha/leitura", content=csv.encode()).json()
    assert [t["modalidade"] for t in lido["treinos"]] == [esporte]
    assert [x["motivo"] for x in lido["recusadas"]] == [motivo]

    r = api.post("/api/metas/anuais", json={"ano": 2026, "medida": f"distancia_{outro}", "alvo": 100_000})
    assert (r.status_code, r.json()["detail"]) == (422, {"medida": motivo})
    meta = {"ano": 2026, "medida": f"distancia_{esporte}", "alvo": 100_000}
    assert api.post("/api/metas/anuais", json=meta).status_code == 204
    prova = {"nome": "Prova", "data": "2027-03-01", "distancia_m": 10_000, "tempo_desejado_s": 3000}
    assert api.post("/api/metas/provas", json=prova).status_code == (204 if esporte == "corrida" else 422)

    arquivos = {"corrida": treino_fit(CORRIDA), "pedal": treino_fit(PEDAL, potencia=180, metros_por_s=8.0)}
    r = api.post(ENVIO, content=arquivos[outro])
    assert (r.status_code, r.json()["detail"]) == (422, motivo)
    assert sessao.scalar(select(func.count()).select_from(Atividade)) == 0
    assert api.post(ENVIO, content=arquivos[esporte]).status_code == 201


# O que continua aberto com o plano vencido. Uma rota nova fora desta lista precisa do bloqueio.
ABERTAS = (
    "/saude",
    "/api/conta",
    "/api/eu",
    "/api/sessoes",
    "/api/google/",
    "/api/admin/",
    "/api/assinatura",
    "/api/pagamentos",
    "/api/garmin",
    "/api/sincronizacao",
    "/api/dados",
)


def test_vencido_nao_alcanca_nenhuma_rota_de_dados(api, com_dados):
    assinar(com_dados, "teste", valida_ate=ONTEM)
    rotas = [
        (metodo.upper(), caminho)
        for caminho, metodos in app.openapi()["paths"].items()
        for metodo in metodos
        if not caminho.startswith(ABERTAS)
    ]
    assert {"/api/hoje", "/api/situacao", "/api/metas", "/api/planilha", ENVIO} <= {c for _, c in rotas}
    for metodo, caminho in rotas:
        r = api.request(metodo, caminho.replace("{id}", "1"))
        assert r.status_code == 402, (metodo, caminho)


@pytest.mark.parametrize(
    ("campos", "fechada"),
    [
        ({"valida_ate": ONTEM}, True),
        ({"valida_ate": HOJE}, False),
        ({"valida_ate": None}, False),
        ({"situacao": "cancelada", "valida_ate": HOJE}, True),
        ({"situacao": "pendente", "valida_ate": None}, True),
    ],
)
@pytest.mark.parametrize("plano", ["teste", "dois_esportes"])
def test_so_o_plano_em_dia_abre_as_telas(api, com_dados, plano, campos, fechada):
    assinar(com_dados, plano, **campos)
    assert api.get("/api/hoje").status_code == (402 if fechada else 200)
    assert api.get("/api/assinatura").json()["bloqueada"] is fechada


def test_conta_sem_plano_nao_e_bloqueada(api, com_dados):
    assinar(com_dados, None)
    assert api.get("/api/hoje").status_code == 200
    assert api.get("/api/assinatura").json()["bloqueada"] is False


def test_vencido_baixa_e_apaga_os_dados_e_renovar_devolve_tudo(api, com_dados):
    antes = api.get("/api/atividades").json()
    assinar(com_dados, "dois_esportes", valida_ate=ONTEM)
    assert api.get("/api/eu").status_code == 200
    assert api.get("/api/garmin").status_code == 200
    assert api.get("/api/dados").status_code == 200
    assinar(com_dados, "dois_esportes", valida_ate=HOJE + timedelta(days=30))
    assert api.get("/api/atividades").json() == antes
    assinar(com_dados, "dois_esportes", valida_ate=ONTEM)
    r = api.request("DELETE", "/api/dados", json={"confirmacao": "APAGAR TUDO"})
    assert r.status_code == 204


@pytest.mark.parametrize("esporte", OUTRO)
def test_planilha_sem_modalidade_vale_o_esporte_do_plano(api, sessao, esporte):
    assinar(sessao, "um_esporte", esporte)
    csv = "Data;Treino\n29/12/2026;Leve\n30/12/2026;Natação\n"
    lido = api.post("/api/planilha/leitura", content=csv.encode()).json()
    assert [t["modalidade"] for t in lido["treinos"]] == [esporte]
    assert len(lido["recusadas"]) == 1
    assert lido["avisos"][0].endswith(f"entra como {esporte}")


def test_substituir_a_planilha_nao_apaga_o_outro_esporte(api, cadastros):
    assinar(cadastros, "um_esporte", "corrida")
    novo = {"data": f"{HOJE}", "modalidade": "corrida", "nome": "Novo"}
    assert api.post("/api/planilha/importar", json={"treinos": [novo], "substituir": True}).status_code == 200
    assinar(cadastros, "dois_esportes")
    dias = api.get("/api/planilha").json()["dias"]
    assert {t["nome"] for d in dias for t in d["treinos"]} == {"Novo", "pedal"}


def test_treino_escondido_e_exportado_e_nao_pode_ser_excluido(api, sessao):
    r = api.post(ENVIO, content=treino_fit(PEDAL, potencia=180, metros_por_s=8.0))
    assert r.status_code == 201
    assinar(sessao, "um_esporte", "corrida")
    assert api.get("/api/situacao").json() == {"origem": None, "ultimo_dia": None, "esporte": "corrida"}
    assert api.delete(f"/api/atividades/{r.json()['id']}").status_code == 404
    tabelas = api.get("/api/dados").json()["tabelas"]
    assert all(tabelas[t]["linhas"] for t in ("atividades", "voltas", "melhores_marcas"))


@pytest.mark.parametrize("ate", [HOJE, ONTEM])
def test_a_sincronizacao_guarda_o_outro_esporte_e_continua_com_o_plano_vencido(conta, sessao, ate):  # noqa: F811
    # O Garmin de mentira só tem corridas.
    assinar(sessao, "um_esporte", "pedal", valida_ate=ate)
    rodar(sessao)
    assert set(sessao.scalars(select(Atividade.modalidade))) == {"corrida"}
