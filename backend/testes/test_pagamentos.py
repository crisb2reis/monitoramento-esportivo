"""Cobrança das assinaturas, com um Mercado Pago de mentira."""

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mercado_pago_falso import SEGREDO, TOKEN
from pydantic import SecretStr
from sqlalchemy import delete, insert, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_isolamento import ana, bia, como_a_api, limpo  # noqa: F401

from app import banco, datas, pagamentos
from app.banco import identificar, motor
from app.config import config
from app.main import app
from app.modelos import Assinatura, Pagamento
from app.pagamentos import PLANOS, fim_do_periodo

HOJE = date(2026, 12, 30)
DOIS = {"plano": "dois_esportes"}
CORRIDA = {"plano": "um_esporte", "modalidade": "corrida"}
ANUAL = {"plano": "dois_esportes_anual"}


@pytest.fixture(autouse=True)
def dia_fixo(monkeypatch):
    monkeypatch.setattr(datas, "hoje", lambda: HOJE)


def comprar(cliente, mercado, plano=DOIS, status="processed") -> str:
    """Do botão até o aviso do Mercado Pago. Devolve o número da ordem."""
    r = cliente.post("/api/pagamentos", json=plano)
    assert r.status_code == 201, r.text
    ordem = r.json()["endereco"].rsplit("/", 1)[1]
    avisar(cliente, mercado, ordem, status)
    return ordem


def avisar(cliente, mercado, ordem, status) -> None:
    mercado.mudar(ordem, status)
    # O Mercado Pago não tem sessão no painel.
    r = cliente.post("/api/pagamentos/avisos", json=mercado.assinar(ordem), headers={"Authorization": ""})
    assert r.status_code == 204, r.text


def ver(cliente) -> dict:
    return cliente.get("/api/assinatura").json()


def dar_plano(s, plano: str, valida_ate: date | None, situacao="ativa", modalidade=None) -> None:
    identificar(s, None)
    s.execute(delete(Assinatura.__table__))
    valores = dict(plano=plano, valida_ate=valida_ate, situacao=situacao, modalidade=modalidade)
    s.execute(insert(Assinatura).values(usuario_id=1, **valores))
    s.commit()
    identificar(s, 1)


def test_os_precos_sao_os_mesmos_da_pagina_de_entrada():
    codigo = (Path(__file__).parents[2] / "frontend/lib/planos.ts").read_text()
    achados = re.findall(r"codigo: '(\w+)'.*?centavos: (\d+), periodo: '(\w+)'", codigo)
    assert {c: (int(v), {"mês": 1, "ano": 12}[p]) for c, v, p in achados} == {
        c: (v, meses) for c, (v, meses, _) in PLANOS.items()
    }


@pytest.mark.parametrize(
    ("inicio", "meses", "fim"),
    [
        (date(2026, 12, 30), 1, date(2027, 1, 29)),
        (date(2027, 1, 1), 1, date(2027, 1, 31)),
        (date(2027, 1, 31), 1, date(2027, 2, 28)),
        (date(2027, 3, 1), 1, date(2027, 3, 31)),
        (date(2026, 12, 30), 12, date(2027, 12, 29)),
        (date(2028, 2, 29), 12, date(2029, 2, 28)),
    ],
)
def test_fim_do_periodo(inicio, meses, fim):
    assert fim_do_periodo(inicio, meses) == fim


def test_sem_token_a_cobranca_fica_desligada(api):
    assert ver(api) == {
        "cobranca": False,
        "plano": None,
        "modalidade": None,
        "ativa": False,
        "valida_ate": None,
        "pagamentos": [],
    }
    assert api.post("/api/pagamentos", json=DOIS).status_code == 503
    assert api.post("/api/pagamentos/conferir").status_code == 503
    aviso = {"ordem": "ORD1", "assinatura": "", "pedido": ""}
    assert api.post("/api/pagamentos/avisos", json=aviso).status_code == 503


@pytest.mark.parametrize(
    ("rota", "corpo"), [("/api/pagamentos", DOIS), ("/api/pagamentos/conferir", None), ("/api/assinatura", 0)]
)
def test_so_quem_entrou_paga(visitante, mercado, rota, corpo):
    r = visitante.get(rota) if corpo == 0 else visitante.post(rota, json=corpo)
    assert r.status_code == 401
    assert mercado.pedidos == []


def test_a_cobranca_leva_so_o_plano_e_aceita_pix_e_credito(api, mercado):
    r = api.post("/api/pagamentos", json=CORRIDA)
    assert (r.status_code, r.json()) == (201, {"endereco": "https://pagar.invalid/ORD001ABC"})
    [(rota, corpo)] = mercado.pedidos
    referencia = corpo.pop("external_reference")
    assert re.fullmatch(r"[0-9a-f]{32}", referencia) and mercado.chaves == [referencia]
    assert rota == "POST /v1/orders"
    # Sem HTTPS, o Mercado Pago não recebe o endereço de volta. Nenhum dado da pessoa vai junto.
    assert corpo == {
        "type": "online",
        "processing_mode": "manual",
        "total_amount": "19.90",
        "description": "Um esporte, 1 mês",
        "expiration_time": "P1D",
        "items": [{"title": "Um esporte, 1 mês", "quantity": 1, "unit_price": "19.90"}],
        "config": {"payment_method": {"not_allowed_types": ["ticket", "debit_card"], "max_installments": 1}},
    }


def test_com_https_a_pessoa_volta_para_a_assinatura(api, mercado, monkeypatch):
    monkeypatch.setattr(config, "endereco_do_painel", "https://painel.invalid/")
    api.post("/api/pagamentos", json=ANUAL)
    corpo = mercado.pedidos[0][1]
    volta = "https://painel.invalid/assinatura"
    assert corpo["total_amount"] == "199.90"
    assert corpo["config"]["online"] == {
        "success_url": volta,
        "failure_url": volta,
        "pending_url": volta,
        "auto_return": "approved",
    }


@pytest.mark.parametrize(
    "pedido",
    [
        {"plano": "um_esporte"},
        {"plano": "dois_esportes", "modalidade": "corrida"},
        {"plano": "um_esporte", "modalidade": "natacao"},
        {"plano": "teste"},
        {},
    ],
)
def test_pedido_invalido_nao_vira_cobranca(api, mercado, pedido):
    assert api.post("/api/pagamentos", json=pedido).status_code == 422
    assert mercado.pedidos == []


def test_o_aviso_libera_o_plano_uma_vez_so(api, mercado):
    ordem = comprar(api, mercado, CORRIDA)
    esperado = {
        "cobranca": True,
        "plano": "um_esporte",
        "modalidade": "corrida",
        "ativa": True,
        "valida_ate": "2027-01-29",
        "pagamentos": [
            {
                "plano": "um_esporte",
                "modalidade": "corrida",
                "centavos": 1990,
                "situacao": "pago",
                "dia": datas.dia_local(datetime.now(UTC)).isoformat(),
                "vale_ate": "2027-01-29",
                "endereco": None,
            }
        ],
    }
    assert ver(api) == esperado
    # O Mercado Pago repete avisos, e a pessoa pode voltar ao painel ao mesmo tempo.
    avisar(api, mercado, ordem, "processed")
    assert api.post("/api/pagamentos/conferir").status_code == 204
    assert ver(api) == esperado


def test_sem_aviso_a_volta_ao_painel_confere_o_pagamento(api, mercado):
    ordem = api.post("/api/pagamentos", json=DOIS).json()["endereco"].rsplit("/", 1)[1]
    assert api.post("/api/pagamentos/conferir").status_code == 204
    [pendente] = ver(api)["pagamentos"]
    assert (pendente["situacao"], pendente["endereco"]) == ("pendente", f"https://pagar.invalid/{ordem}")
    mercado.mudar(ordem, "processed")
    api.post("/api/pagamentos/conferir")
    assert ver(api)["ativa"]


@pytest.mark.parametrize("status", ["created", "processing", "action_required", "estado-novo"])
def test_enquanto_nao_confirma_nada_e_liberado(api, mercado, status):
    comprar(api, mercado, status=status)
    assert ver(api)["plano"] is None
    assert ver(api)["pagamentos"][0]["situacao"] == "pendente"


@pytest.mark.parametrize("status", ["canceled", "expired", "failed"])
def test_pagamento_que_nao_deu_certo(api, mercado, status):
    ordem = comprar(api, mercado, status=status)
    assert ver(api)["pagamentos"][0] | {"dia": ""} == {
        "plano": "dois_esportes",
        "modalidade": None,
        "centavos": 2490,
        "situacao": "cancelado",
        "dia": "",
        "vale_ate": None,
        "endereco": None,
    }
    assert ver(api)["plano"] is None
    # A pessoa pode acertar o cartão na mesma página.
    avisar(api, mercado, ordem, "processed")
    assert ver(api)["ativa"]


@pytest.mark.parametrize("mudanca", [{"total_amount": "1.00"}, {"external_reference": "de-outra-venda"}])
def test_ordem_que_nao_combina_nao_libera_nada(api, mercado, mudanca, caplog):
    ordem = api.post("/api/pagamentos", json=DOIS).json()["endereco"].rsplit("/", 1)[1]
    mercado.ordens[ordem] |= mudanca
    avisar(api, mercado, ordem, "processed")
    assert ver(api)["plano"] is None
    assert "não combina" in caplog.text


def test_pagar_antes_do_fim_soma_os_dias(api, sessao, mercado):
    dar_plano(sessao, "teste", HOJE + timedelta(days=7))
    comprar(api, mercado)
    assert ver(api)["valida_ate"] == "2027-02-06"
    comprar(api, mercado, ANUAL)
    assert (ver(api)["plano"], ver(api)["valida_ate"]) == ("dois_esportes_anual", "2028-02-06")


@pytest.mark.parametrize(("situacao", "fim"), [("ativa", -1), ("cancelada", 10), ("pendente", 10)])
def test_assinatura_parada_recomeca_hoje(api, sessao, mercado, situacao, fim):
    dar_plano(sessao, "dois_esportes", HOJE + timedelta(days=fim), situacao)
    assert ver(api)["ativa"] is False
    comprar(api, mercado, CORRIDA)
    assert (ver(api)["ativa"], ver(api)["valida_ate"]) == (True, "2027-01-29")


def test_quem_tem_dois_esportes_em_dia_nao_compra_um(api, sessao, mercado):
    dar_plano(sessao, "dois_esportes_anual", HOJE)
    assert api.post("/api/pagamentos", json=CORRIDA).status_code == 409
    assert mercado.pedidos == []


def test_conta_sem_prazo_nao_precisa_pagar(api, sessao, mercado):
    dar_plano(sessao, "dois_esportes", None)
    assert ver(api)["ativa"]
    assert api.post("/api/pagamentos", json=DOIS).status_code == 409


def test_pagamento_em_andamento_nao_tira_o_sem_prazo(api, sessao, mercado):
    ordem = api.post("/api/pagamentos", json=DOIS).json()["endereco"].rsplit("/", 1)[1]
    dar_plano(sessao, "dois_esportes", None)
    avisar(api, mercado, ordem, "processed")
    assert (ver(api)["ativa"], ver(api)["valida_ate"]) == (True, None)


def test_quem_desistiu_volta_para_a_mesma_cobranca(api, sessao, mercado):
    primeira = api.post("/api/pagamentos", json=DOIS).json()
    assert api.post("/api/pagamentos", json=DOIS).json() == primeira
    assert api.post("/api/pagamentos", json=CORRIDA).json() != primeira
    # O endereço vale um dia. Depois disso, a cobrança é outra.
    sessao.execute(update(Pagamento).values(criado_em=datetime.now(UTC) - timedelta(hours=25)))
    sessao.commit()
    assert all(p["endereco"] is None for p in ver(api)["pagamentos"])
    assert api.post("/api/pagamentos", json=DOIS).json() != primeira


@pytest.mark.parametrize("status", ["refunded", "charged_back"])
def test_devolucao_encerra_a_assinatura(api, mercado, status):
    ordem = comprar(api, mercado)
    avisar(api, mercado, ordem, status)
    assert (ver(api)["ativa"], ver(api)["pagamentos"][0]["situacao"]) == (False, "estornado")
    # Um aviso atrasado não devolve o acesso.
    avisar(api, mercado, ordem, "processed")
    assert not ver(api)["ativa"]


def test_devolver_o_ultimo_de_dois_volta_ao_primeiro(api, mercado):
    comprar(api, mercado, CORRIDA)
    ultimo = comprar(api, mercado, ANUAL)
    avisar(api, mercado, ultimo, "refunded")
    a = ver(api)
    assert (a["ativa"], a["plano"], a["modalidade"], a["valida_ate"]) == (
        True,
        "um_esporte",
        "corrida",
        "2027-01-29",
    )


def test_devolver_o_primeiro_de_dois_tira_so_os_dias_dele(api, mercado):
    primeiro = comprar(api, mercado, CORRIDA)
    comprar(api, mercado)
    assert ver(api)["valida_ate"] == "2027-02-28"
    avisar(api, mercado, primeiro, "refunded")
    a = ver(api)
    # O segundo começava em 30 de janeiro e tem 30 dias. Agora começa hoje.
    assert (a["ativa"], a["plano"], a["valida_ate"]) == (True, "dois_esportes", "2027-01-28")


def test_devolver_um_periodo_que_ja_passou_nao_muda_o_atual(api, mercado, monkeypatch):
    velho = comprar(api, mercado)
    depois = HOJE + timedelta(days=60)
    monkeypatch.setattr(datas, "hoje", lambda: depois)
    comprar(api, mercado)
    antes = ver(api)["valida_ate"]
    avisar(api, mercado, velho, "refunded")
    assert (ver(api)["ativa"], ver(api)["valida_ate"]) == (True, antes)


def test_devolucao_nao_tira_o_plano_sem_prazo(api, sessao, mercado):
    ordem = comprar(api, mercado)
    dar_plano(sessao, "dois_esportes", None)
    avisar(api, mercado, ordem, "refunded")
    assert ver(api)["ativa"]


def test_aviso_falso_e_recusado_sem_consultar_nada(api, mercado):
    ordem = api.post("/api/pagamentos", json=DOIS).json()["endereco"].rsplit("/", 1)[1]
    mercado.mudar(ordem, "processed")
    mercado.pedidos.clear()
    certo = mercado.assinar(ordem)
    falsos = [
        mercado.assinar(ordem, segredo="outro"),
        certo | {"ordem": "ORD999"},
        certo | {"pedido": "outro"},
        certo | {"assinatura": ""},
        certo | {"assinatura": "ts=1,v1=ã"},
        certo | {"assinatura": certo["assinatura"].replace("ts=1", "ts=2")},
    ]
    assert [api.post("/api/pagamentos/avisos", json=f).status_code for f in falsos] == [401] * len(falsos)
    assert mercado.pedidos == []


def test_sem_a_chave_dos_avisos_nenhum_e_aceito(api, mercado, monkeypatch):
    monkeypatch.setattr(config, "mercado_pago_assinatura_secreta", SecretStr(""))
    assert api.post("/api/pagamentos/avisos", json=mercado.assinar("ORD1", segredo="")).status_code == 503


def test_aviso_de_ordem_desconhecida_e_aceito_e_ignorado(api, mercado):
    assert api.post("/api/pagamentos/avisos", json=mercado.assinar("ORD-DE-FORA")).status_code == 204
    assert mercado.pedidos == []


@pytest.mark.parametrize(
    ("codigo", "corpo"),
    [(500, "{}"), (401, "{}"), (302, "{}"), (201, "não é json"), (201, "[]"), (201, "{}")],
)
def test_mercado_pago_com_problema(api, mercado, codigo, corpo):
    ordem = api.post("/api/pagamentos", json=DOIS).json()["endereco"].rsplit("/", 1)[1]
    aviso = mercado.assinar(ordem)
    mercado.codigo, mercado.corpo = codigo, corpo
    assert api.post("/api/pagamentos", json=ANUAL).status_code == 502
    # Sem um 200, o Mercado Pago manda o aviso de novo mais tarde.
    assert api.post("/api/pagamentos/avisos", json=aviso).status_code == 502
    assert api.post("/api/pagamentos/conferir").status_code == 502
    assert [p["situacao"] for p in ver(api)["pagamentos"]] == ["pendente"]


def test_segredos_e_endereco_de_pagamento_fora_dos_registros(api, mercado, caplog, capfd):
    caplog.set_level(logging.DEBUG)
    comprar(api, mercado)
    mercado.codigo = 500
    api.post("/api/pagamentos", json=ANUAL)
    tudo = caplog.text + "".join(capfd.readouterr())
    assert "O Mercado Pago respondeu 500" in tudo
    for segredo in (TOKEN, SEGREDO, "pagar.invalid"):
        assert segredo not in tudo


def test_a_conta_nao_se_da_um_plano(api, sessao):
    dar_plano(sessao, "teste", HOJE)
    with pytest.raises(DBAPIError, match="InsufficientPrivilege"):
        sessao.execute(text("UPDATE assinaturas SET plano = 'dois_esportes'"))


def test_o_pagamento_de_uma_nao_libera_a_outra(ana, bia, como_a_api, mercado):  # noqa: F811
    antes = ver(bia)
    comprar(ana, mercado, CORRIDA)
    assert ver(ana)["plano"] == "um_esporte"
    assert ver(bia) == antes
    with Session(como_a_api) as s:
        # Sem conta identificada, a API só descobre de quem é uma ordem.
        assert s.execute(select(Pagamento.__table__.c.usuario_id)).all()
        with pytest.raises(DBAPIError, match="InsufficientPrivilege"):
            s.execute(select(Pagamento.__table__.c.centavos))


def test_avisos_ao_mesmo_tempo_valem_um_periodo_por_pagamento(ana, como_a_api, mercado, monkeypatch):  # noqa: F811
    ordens = [
        ana.post("/api/pagamentos", json=p).json()["endereco"].rsplit("/", 1)[1] for p in (CORRIDA, ANUAL)
    ]
    for ordem in ordens:
        mercado.mudar(ordem, "processed")

    def avisar_de_novo(ordem):
        return TestClient(app).post("/api/pagamentos/avisos", json=mercado.assinar(ordem)).status_code

    with ThreadPoolExecutor(8) as fila:
        assert set(fila.map(avisar_de_novo, ordens * 4)) == {204}
    # Um mês e um ano, em qualquer ordem
    assert ver(ana)["valida_ate"] in ("2028-01-29", "2028-01-28", "2028-01-30")


def test_a_conexao_com_o_banco_fica_livre_durante_a_consulta(ana, como_a_api, mercado, monkeypatch):  # noqa: F811
    criar, abertas = pagamentos.mercado_pago.criar_ordem, []

    def olhar(*valores):
        abertas.append(banco.motor.pool.checkedout())
        return criar(*valores)

    monkeypatch.setattr(pagamentos.mercado_pago, "criar_ordem", olhar)
    ana.post("/api/pagamentos", json=ANUAL)
    assert abertas == [0]
    with motor.connect() as c:
        assert c.scalar(text("SELECT count(*) FROM pagamentos WHERE ordem LIKE 'ORD0%'")) == 1
