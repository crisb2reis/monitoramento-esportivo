import logging
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select, update

from app.chave import chave_salva, estado, registrar_resposta
from app.datas import hoje
from app.gravacao import gravar
from app.modelos import Atividade, ConexaoGarmin, Hrv, Marca, Mes, Noite, ResumoDiario, Sincronizacao, Volta

CHAVE = "chave-de-teste"
RECUSADA = "chave-recusada-456"
DESCONECTADO = {
    "estado": "desconectado",
    "cadastrada_em": None,
    "vence_em": None,
    "dias_restantes": None,
    "tem_dados": False,
}


def em(dias: int) -> str:
    return (hoje() + timedelta(days=dias)).isoformat()


def cadastrar(api, chave=CHAVE, dias=90):
    return api.post("/api/garmin", json={"chave": chave, "vence_em": em(dias)})


@pytest.fixture
def importados(sessao):
    """Um registro real em cada tabela importada."""
    dia, comum = date(2026, 12, 1), {"origem": "garmin"}
    treino = {"data_local": dia, "modalidade": "corrida", "nome": "x", "distancia_m": 1000, "duracao_s": 300}
    gravar(sessao, Atividade, [comum | treino | {"id_origem": "1"}])
    id_ = sessao.scalar(select(Atividade.id))
    gravar(sessao, Volta, [{"atividade_id": id_, "numero": 1, "distancia_m": 1000, "duracao_s": 300}])
    gravar(sessao, Marca, [{"atividade_id": id_, "medida": "tempo", "referencia": 1000, "valor": 300}])
    for tabela in (Noite, Hrv, ResumoDiario):
        gravar(sessao, tabela, [comum | {"data": dia}])
    gravar(sessao, Mes, [comum | {"mes": dia}])
    sessao.add(Sincronizacao())
    sessao.commit()


def contar(sessao) -> list[int]:
    tabelas = (Atividade, Volta, Marca, Noite, Hrv, ResumoDiario, Mes, Sincronizacao)
    return [sessao.scalar(select(func.count()).select_from(t)) for t in tabelas]


def test_chave_valida_e_testada_cifrada_e_nunca_devolvida(api, sessao, servidor, cofre_aberto, caplog):
    caplog.set_level(logging.DEBUG)
    assert api.get("/api/garmin").json() == DESCONECTADO
    r = cadastrar(api, chave=f"  {CHAVE}\n")
    esperado = {
        "estado": "ativa",
        "cadastrada_em": em(0),
        "vence_em": em(90),
        "dias_restantes": 90,
        "tem_dados": False,
    }
    assert (r.status_code, r.json()) == (200, esperado)
    assert api.get("/api/garmin").json() == esperado
    assert [metodo for metodo, _ in servidor] == ["POST", "GET"]
    assert CHAVE.encode() not in sessao.scalar(select(ConexaoGarmin.chave_cifrada))
    assert chave_salva(sessao) == CHAVE
    assert CHAVE not in caplog.text


def test_chave_recusada_nao_substitui_a_atual(api, sessao, servidor, cofre_aberto):
    cadastrar(api)
    r = cadastrar(api, chave=RECUSADA, dias=30)
    assert r.status_code == 400
    assert "recusou a chave" in r.json()["detail"]
    assert RECUSADA not in r.text and "dado-pessoal" not in r.text
    assert chave_salva(sessao) == CHAVE


def test_garmin_fora_do_ar_nao_culpa_a_chave(api, cofre_aberto):
    r = cadastrar(api)
    assert r.status_code == 502
    assert "Nada foi alterado" in r.json()["detail"]
    assert api.get("/api/garmin").json() == DESCONECTADO


def test_sem_chave_de_cifragem_explica_e_nao_chama_o_garmin(api, servidor):
    r = cadastrar(api)
    assert r.status_code == 503
    assert "CHAVE_DE_CIFRAGEM" in r.json()["detail"]
    assert servidor == []


@pytest.mark.parametrize(
    ("chave", "dias"),
    [("", 90), ("  ", 90), ("duas partes", 90), ("não-ascii", 90), ("a\nb", 90), ("a" * 5000, 90)]
    + [(CHAVE, -1), (CHAVE, 367)],
)
def test_entrada_invalida_e_recusada_sem_ser_repetida(api, servidor, cofre_aberto, chave, dias):
    r = cadastrar(api, chave, dias)
    assert r.status_code == 422
    assert servidor == []
    assert not chave.strip() or chave not in r.text


@pytest.mark.parametrize(
    ("dias", "esperado"),
    [(366, "ativa"), (31, "ativa"), (30, "vence_em_breve"), (8, "vence_em_breve"), (7, "ultimos_dias")]
    + [(0, "ultimos_dias"), (-1, "vencida")],
)
def test_aviso_com_30_dias_e_destaque_com_7(dias, esperado):
    dia = date(2026, 12, 29)
    assert estado(dia + timedelta(days=dias), False, dia) == esperado
    assert estado(dia + timedelta(days=dias), True, dia) == ("vencida" if dias < 0 else "recusada")


def test_com_a_chave_vencida_ou_removida_as_telas_continuam(api, sessao, com_dados, servidor, cofre_aberto):
    cadastrar(api)
    registrar_resposta(sessao, CHAVE, recusada=True)
    assert api.get("/api/garmin").json()["estado"] == "recusada"
    assert api.get("/api/hoje").status_code == 200
    sessao.execute(update(ConexaoGarmin).values(vence_em=hoje() - timedelta(days=1)))
    sessao.commit()
    assert api.get("/api/garmin").json()["estado"] == "vencida"
    assert api.get("/api/hoje").status_code == 200


def test_trocar_a_chave_mantem_o_historico(api, sessao, importados, servidor, cofre_aberto):
    cadastrar(api, dias=5)
    registrar_resposta(sessao, CHAVE, recusada=True)
    antes = contar(sessao)
    r = cadastrar(api, dias=180)
    assert (r.json()["estado"], r.json()["vence_em"], r.json()["tem_dados"]) == ("ativa", em(180), True)
    assert contar(sessao) == antes


def test_desconectar_mantem_ou_apaga_os_dados(api, sessao, importados, servidor, cofre_aberto):
    cadastrar(api)
    assert api.delete("/api/garmin").status_code == 422
    assert api.delete("/api/garmin?dados=talvez").status_code == 422
    assert api.get("/api/garmin").json()["estado"] == "ativa"

    assert api.delete("/api/garmin?dados=manter").json() == DESCONECTADO | {"tem_dados": True}
    assert contar(sessao) == [1] * 8 and chave_salva(sessao) is None

    cadastrar(api)
    assert api.delete("/api/garmin?dados=apagar").json() == DESCONECTADO
    assert contar(sessao) == [0] * 8 and chave_salva(sessao) is None


def test_apagar_nao_toca_nos_dados_ficticios(api, com_dados, servidor, cofre_aberto):
    cadastrar(api)
    api.delete("/api/garmin?dados=apagar")
    assert api.get("/api/hoje").status_code == 200
