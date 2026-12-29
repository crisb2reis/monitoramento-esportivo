import logging
import subprocess
import sys
import traceback
from datetime import date

import pytest
from conftest import SENHA
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import insert, text
from sqlalchemy.exc import DataError, IntegrityError

from app import cofre, rotas
from app.config import config
from app.main import app
from app.modelos import Hrv, Noite

CHAVE_DO_GARMIN = "chave-pessoal-de-mentira"
DADO_DE_SAUDE = 987654321


@pytest.fixture
def cofre_aberto(monkeypatch):
    chave = Fernet.generate_key().decode()
    monkeypatch.setattr(config, "chave_de_cifragem", SecretStr(chave))
    return chave


def test_chave_do_garmin_cifrada_volta_so_com_a_chave_de_cifragem(cofre_aberto, monkeypatch):
    cifrada = cofre.cifrar(CHAVE_DO_GARMIN)
    assert CHAVE_DO_GARMIN.encode() not in cifrada
    assert cofre.decifrar(cifrada) == CHAVE_DO_GARMIN
    # Quem tem só a cópia do banco não tem a chave de cifragem.
    monkeypatch.setattr(config, "chave_de_cifragem", SecretStr(Fernet.generate_key().decode()))
    with pytest.raises(cofre.CofreFechado, match="mudou"):
        cofre.decifrar(cifrada)


@pytest.mark.parametrize(("valor", "aviso"), [("", "Falta"), ("curta-demais", "não é válida")])
def test_sem_chave_de_cifragem_nada_e_guardado(monkeypatch, valor, aviso):
    monkeypatch.setattr(config, "chave_de_cifragem", SecretStr(valor))
    with pytest.raises(cofre.CofreFechado, match=aviso) as erro:
        cofre.cifrar(CHAVE_DO_GARMIN)
    assert "curta-demais" not in str(erro.value)


def test_o_comando_cria_uma_chave_valida():
    saida = subprocess.run([sys.executable, "-m", "app.cofre"], capture_output=True, text=True, check=True)
    nome, chave = saida.stdout.strip().split("=", 1)
    assert nome == "CHAVE_DE_CIFRAGEM"
    Fernet(chave)


def test_logs_nao_trazem_chave_token_senha_nem_dados(
    api, com_dados, cofre_aberto, caplog, capfd, monkeypatch
):
    caplog.set_level(logging.DEBUG)
    token = api.headers["Authorization"].removeprefix("Bearer ")
    api.post("/api/sessoes", json={"usuario": "atleta", "senha": SENHA})
    api.post("/api/sessoes", json={"usuario": "atleta", "senha": "senha-errada-789"})
    api.post("/api/conta", json={"usuario": "atleta", "senha": ["senha-errada-789"]})
    api.get("/api/hoje")
    cofre.decifrar(cofre.cifrar(CHAVE_DO_GARMIN))

    # Um erro inesperado do banco também vai para o log do servidor, com o rastro completo.
    def falhar(s):
        s.execute(text("SELECT 1 / (CAST(:v AS bigint) - CAST(:v AS bigint))"), {"v": DADO_DE_SAUDE})

    monkeypatch.setattr(rotas, "ultimo_dia", falhar)
    with pytest.raises(DataError) as erro:
        api.get("/api/hoje")
    logging.error("Erro inesperado", exc_info=erro.value)
    with TestClient(app, raise_server_exceptions=False) as cliente:
        resposta = cliente.get("/api/hoje", headers=api.headers)
    assert (resposta.status_code, resposta.text) == (500, "Internal Server Error")

    tudo = caplog.text + "".join(capfd.readouterr())
    assert "DivisionByZero" in tudo
    for segredo in (token, SENHA, "senha-errada-789", CHAVE_DO_GARMIN, cofre_aberto, str(DADO_DE_SAUDE)):
        assert segredo not in tudo


@pytest.mark.parametrize(
    ("tabela", "valores", "onde"),
    [
        (Hrv, {"media_ms": DADO_DE_SAUDE, "origem": None}, "NotNullViolation (SQLSTATE 23502) hrv origem"),
        (
            Noite,
            {"duracao_s": DADO_DE_SAUDE, "origem": "ficticio", "desvio_utc_min": 60},
            "CheckViolation (SQLSTATE 23514) noites ck_noites_horario_com_desvio",
        ),
    ],
)
def test_linha_recusada_pelo_banco_nao_aparece_no_erro(sessao, tabela, valores, onde):
    with pytest.raises(IntegrityError) as erro:
        sessao.execute(insert(tabela).values(data=date(2030, 1, 1), **valores))
    rastro = "".join(traceback.format_exception(erro.value))
    assert onde in rastro
    assert str(DADO_DE_SAUDE) not in rastro


def test_outro_site_nao_pode_ler_a_api(api):
    r = api.get("/api/situacao", headers={"Origin": "https://outro.exemplo"})
    assert "access-control-allow-origin" not in r.headers
    pergunta = {"Origin": "https://outro.exemplo", "Access-Control-Request-Method": "GET"}
    assert api.options("/api/situacao", headers=pergunta).status_code == 405


@pytest.mark.parametrize(
    "rota",
    [
        "/api/atividades/99999999999999999999",
        "/api/atividades/-1",
        "/api/atividades?inicio=99999999999",
        "/api/comparar?a=99999999999",
        "/api/calendario?mes=0000-01",
        "/api/calendario?mes=%D9%A2%D9%A0%D9%A2%D9%A6-01",
        "/api/atividades?modalidade=corrida'--",
    ],
)
def test_valores_fora_do_esperado_sao_recusados(api, com_dados, rota):
    assert api.get(rota).status_code == 422


@pytest.mark.parametrize("rota", ["/api/sessoes", "/api/conta"])
@pytest.mark.parametrize("campo", ["usuario", "senha"])
@pytest.mark.parametrize("invalido", ["\\u0000", "\\ud800"])
def test_caracteres_invalidos_sao_recusados(visitante, rota, campo, invalido):
    valores = {"usuario": "atleta", "senha": SENHA, campo: f"texto-comprido{invalido}"}
    corpo = "{" + ", ".join(f'"{k}": "{v}"' for k, v in valores.items()) + "}"
    r = visitante.post(rota, content=corpo, headers={"Content-Type": "application/json"})
    assert r.status_code == 422
