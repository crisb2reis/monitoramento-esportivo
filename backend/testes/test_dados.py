"""Exportar e apagar os dados da pessoa."""

import json
from datetime import date

from conftest import SENHA
from sqlalchemy import func, select, text

from app import cofre, conta, datas
from app.banco import abrir_instante
from app.gravacao import gravar
from app.modelos import Atividade, Base, ConexaoGarmin, Marca, Noite, Volta

DIA = date(2026, 12, 28)


def encher(s) -> None:
    gravar(s, Noite, [{"data": DIA, "origem": "garmin", "duracao_s": 27_000}])
    comum = {"modalidade": "corrida", "duracao_s": 3000, "data_local": DIA}
    gravar(
        s,
        Atividade,
        [
            comum
            | {"origem": o, "id_origem": "1", "nome": f"Corrida {o}", "trechos": [300, 301]}
            | {"percurso": [[-15.0, -45.0], [-15.1, -45.0]], "metricas": {"tss": 80}}
            for o in ("garmin", "ficticio")
        ],
    )
    for a in s.scalars(select(Atividade)):
        gravar(s, Volta, [{"atividade_id": a.id, "numero": 1, "distancia_m": 1000, "duracao_s": 300}])
        gravar(s, Marca, [{"atividade_id": a.id, "medida": "tempo", "referencia": 1000, "valor": 300}])
    s.add(ConexaoGarmin(usuario_id=1, chave_cifrada=cofre.cifrar("chave-secreta"), vence_em=DIA))
    s.commit()


def linhas(s, tabela) -> int:
    return s.scalar(select(func.count()).select_from(tabela))


def test_exporta_tudo_da_pessoa_com_a_fonte_e_sem_segredos(api, sessao, cofre_aberto):
    encher(sessao)
    api.post(
        "/api/metas/provas",
        json={"nome": "Meia", "data": "2027-06-01", "distancia_m": 21_100, "tempo_desejado_s": 6300},
    )
    api.post("/api/planilha/treinos", json={"data": "2027-06-01", "modalidade": "corrida", "nome": "Leve"})
    r = api.get("/api/dados")
    dados = r.json()
    assert dados["fonte"].startswith("Garmin e arquivos")
    tabelas = dados["tabelas"]
    assert {n: len(t["linhas"]) for n, t in tabelas.items() if t["linhas"]} == {
        "noites": 1,
        "atividades": 1,
        "voltas": 1,
        "melhores_marcas": 1,
        "provas": 1,
        "treinos_planejados": 1,
    }
    assert all(t["fonte"] for t in tabelas.values())
    assert tabelas["atividades"]["linhas"][0]["trechos"] == [300, 301]
    assert tabelas["atividades"]["linhas"][0]["percurso"] == [[-15.0, -45.0], [-15.1, -45.0]]
    assert tabelas["atividades"]["linhas"][0]["metricas"] == {"tss": 80}
    assert tabelas["noites"]["linhas"][0]["data"] == "2026-12-28"
    for segredo in ("chave", "senha", "atleta", "ficticio", "token"):
        assert segredo not in json.dumps(dados).lower()


def test_toda_tabela_e_exportada_ou_fica_de_fora_de_proposito():
    from app.dados import EXPORTADAS

    fora = {
        "conexao_garmin",
        "sincronizacoes",
        "progresso_da_sincronizacao",
        "usuario",
        "sessoes",
        "tentativas_de_entrada",
    }
    assert {t.__tablename__ for t, _ in EXPORTADAS.values()} == set(Base.metadata.tables) - fora


def test_apagar_tudo_exige_a_senha_e_deixa_o_banco_vazio(api, sessao, cofre_aberto):
    encher(sessao)
    apagar = lambda senha: api.request("DELETE", "/api/dados", json={"senha": senha})  # noqa: E731
    assert apagar("senha-errada-1").status_code == 403
    assert apagar("a\0b").status_code == 422
    assert linhas(sessao, Noite) == 1
    assert apagar(SENHA).status_code == 204
    assert {t.name: linhas(sessao, t) for t in Base.metadata.sorted_tables if linhas(sessao, t)} == {}
    assert api.get("/api/dados").status_code == 401
    assert api.get("/api/conta").json() == {"configurada": False}


def test_apagar_tudo_tem_limite_de_tentativas(api, sessao):
    for _ in range(conta.TENTATIVAS):
        assert api.request("DELETE", "/api/dados", json={"senha": "senha-errada-1"}).status_code == 403
    assert api.request("DELETE", "/api/dados", json={"senha": SENHA}).status_code == 429


def test_chave_testada_enquanto_a_conta_e_apagada_nao_e_guardada(api, sessao, cofre_aberto, monkeypatch):
    def apagar_no_meio(_):
        assert api.request("DELETE", "/api/dados", json={"senha": SENHA}).status_code == 204

    monkeypatch.setattr("app.garmin.conexao.testar", apagar_no_meio)
    r = api.post("/api/garmin", json={"chave": "chave-de-teste", "vence_em": str(datas.hoje())})
    assert r.status_code == 401
    assert linhas(sessao, ConexaoGarmin) == 0


def test_a_exportacao_ve_o_banco_em_um_unico_instante(migrado):
    s = next(abrir_instante())
    assert s.scalar(text("SHOW transaction_isolation")) == "repeatable read"
