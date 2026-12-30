import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl, urlsplit

import pytest
from alembic import command
from alembic.config import Config as ConfigAlembic
from google_falso import entrar_com_google
from pydantic import SecretStr
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError, OperationalError

from app.banco import identificar, motor
from app.config import config
from app.conta import TENTATIVAS
from app.ficticios import carregar
from app.modelos import SessaoDeAcesso, TentativaDeEntrada, Usuario
from app.redefinir_senha import redefinir

SENHA = "senha-de-teste-123"


def situacao(cliente) -> dict:
    return cliente.get("/api/conta").json()


def com_token(resposta) -> dict[str, str]:
    return {"Authorization": f"Bearer {resposta.json()['token']}"}


def contas(s) -> list[tuple]:
    identificar(s, None)
    s.expire_all()
    return [tuple(c) for c in s.execute(select(Usuario.google_sub, Usuario.nome, Usuario.senha_hash))]


def test_o_pedido_ao_google_leva_so_o_necessario(visitante):
    um, outro = (visitante.post("/api/google/inicio").json() for _ in range(2))
    endereco = urlsplit(um["endereco"])
    ida = dict(parse_qsl(endereco.query))
    assert f"{endereco.scheme}://{endereco.netloc}" == "https://accounts.google.com"
    assert {c: ida[c] for c in ("client_id", "redirect_uri", "response_type", "scope")} == {
        "client_id": "cliente-de-teste",
        "redirect_uri": "http://localhost:3003/entrar/google/retorno",
        "response_type": "code",
        "scope": "openid email",
    }
    assert ida["code_challenge_method"] == "S256"
    assert len({ida["state"], ida["nonce"], ida["code_challenge"], um["pedido"]}) == 4
    assert um["pedido"] not in um["endereco"] and "segredo-de-teste" not in um["endereco"]
    assert um["pedido"] != outro["pedido"]


def test_cada_conta_google_nova_cria_a_propria_conta(visitante, sem_conta, google):
    assert situacao(visitante) == {
        "configurada": False,
        "com_senha": False,
        "cadastro_aberto": True,
        "google": True,
        "cobranca": False,
    }
    criada = entrar_com_google(visitante, google)
    assert criada.status_code == 201
    assert visitante.get("/api/situacao", headers=com_token(criada)).status_code == 200
    assert situacao(visitante) == {
        "configurada": True,
        "com_senha": False,
        "cadastro_aberto": True,
        "google": True,
        "cobranca": False,
    }

    # Dentro de uma sessão aberta, outra conta não toma o lugar da ligada.
    visitante.headers.update(com_token(criada))
    assert entrar_com_google(visitante, google, "sub-2").status_code == 403
    # A mesma pessoa entra de novo, e a sessão anterior continua.
    assert entrar_com_google(visitante, google).status_code == 201
    assert visitante.get("/api/situacao").status_code == 200
    visitante.headers.pop("Authorization")
    outra = entrar_com_google(visitante, google, "sub-2")
    assert visitante.get("/api/eu", headers=com_token(outra)).json()["admin"] is False
    assert entrar_com_google(visitante, google, "sub-2").status_code == 201
    assert sorted(contas(sem_conta)) == [("sub-1", None, None), ("sub-2", None, None)]


def test_uma_conta_com_senha_nao_fecha_o_cadastro_das_outras(visitante, sem_conta, google):
    """Só acontece se alguém perdeu o acesso ao Google. Quem já está ligado entra como sempre."""
    entrar_com_google(visitante, google)
    entrar_com_google(visitante, google, "sub-2")
    identificar(sem_conta, None)
    perdida = sem_conta.scalars(select(Usuario).where(Usuario.google_sub == "sub-2")).one()
    redefinir(sem_conta, "outra-senha-456", f"conta-{perdida.id}")
    identificar(sem_conta, None)
    assert situacao(visitante) == {
        "configurada": True,
        "com_senha": True,
        "cadastro_aberto": True,
        "google": True,
        "cobranca": False,
    }
    assert entrar_com_google(visitante, google).status_code == 201
    assert entrar_com_google(visitante, google, "sub-3").status_code == 201


def test_conta_nova_comeca_com_os_dados_ficticios(visitante, google, monkeypatch):
    monkeypatch.setattr(config, "dados_ficticios", True)
    r = entrar_com_google(visitante, google)
    assert visitante.get("/api/situacao", headers=com_token(r)).json()["origem"] == "ficticio"


def test_falha_nos_dados_ficticios_nao_impede_a_conta_nova(visitante, google, monkeypatch, caplog):
    def falhar(s):
        raise OperationalError("segredo", {}, Exception())

    monkeypatch.setattr(config, "dados_ficticios", True)
    monkeypatch.setattr(carregar, "carregar", falhar)
    assert entrar_com_google(visitante, google).status_code == 201
    assert "Os dados de exemplo não foram gravados (OperationalError)" in caplog.text


def test_a_conta_com_senha_so_e_ligada_depois_da_senha(api, sessao, google):
    entrada = api.headers.pop("Authorization")
    assert situacao(api) == {
        "configurada": True,
        "com_senha": True,
        "cadastro_aberto": False,
        "google": True,
        "cobranca": False,
    }
    assert entrar_com_google(api, google).status_code == 409
    # Uma sessão inventada ou vencida não prova nada.
    api.headers["Authorization"] = "Bearer inventado"
    assert entrar_com_google(api, google).status_code == 409
    api.headers["Authorization"] = entrada
    vence = select(SessaoDeAcesso.expira_em).scalar_subquery()
    agora = datetime.now(UTC)
    sessao.execute(update(SessaoDeAcesso).values(expira_em=agora - timedelta(seconds=1)))
    sessao.expire_all()
    assert entrar_com_google(api, google).status_code == 409
    sessao.execute(update(SessaoDeAcesso).values(expira_em=agora + timedelta(days=1)))
    sessao.expire_all()
    assert sessao.scalar(select(vence)) > agora

    api.post("/api/sessoes", json={"usuario": "atleta", "senha": "senha-errada-1"})
    ligada = entrar_com_google(api, google)
    assert ligada.status_code == 201
    # A sessão aberta com a senha termina, e a senha não vale mais.
    assert api.get("/api/situacao").status_code == 401
    assert api.get("/api/situacao", headers=com_token(ligada)).status_code == 200
    assert api.post("/api/sessoes", json={"usuario": "atleta", "senha": SENHA}).status_code == 401
    assert situacao(api)["com_senha"] is False
    assert contas(sessao) == [("sub-1", None, None)]
    # As tentativas com o nome antigo saíram com ele. Fica só a feita agora.
    assert sessao.scalar(select(func.count()).select_from(TentativaDeEntrada)) == 1


def test_a_senha_provisoria_permite_trocar_a_conta_google(visitante, sem_conta, google):
    antiga = com_token(entrar_com_google(visitante, google))
    identificar(sem_conta, None)
    nome = redefinir(sem_conta, "outra-senha-456")
    identificar(sem_conta, None)
    assert nome.startswith("conta-")
    assert visitante.get("/api/situacao", headers=antiga).status_code == 401
    # A conta Google antiga não entra mais, nem pega a conta de volta.
    assert entrar_com_google(visitante, google).status_code == 409
    r = visitante.post("/api/sessoes", json={"usuario": nome, "senha": "outra-senha-456"})
    visitante.headers.update(com_token(r))
    assert entrar_com_google(visitante, google, "sub-2").status_code == 201
    assert contas(sem_conta) == [("sub-2", None, None)]


def test_a_volta_de_outro_navegador_e_recusada(visitante, google):
    outro = visitante.post("/api/google/inicio").json()
    for troca in ({"pedido": outro["pedido"]}, {"state": "inventado"}, {"state": "inventadé"}):
        assert entrar_com_google(visitante, google, **troca).status_code == 400
    # Nada disso chegou ao Google.
    assert google.pedidos == []
    assert situacao(visitante)["configurada"] is False


@pytest.mark.parametrize(
    "mudar",
    [
        {"nonce": "de-outra-entrada"},
        {"nonce": None},
        {"aud": "outro-cliente"},
        {"aud": ["cliente-de-teste"]},
        {"azp": "outro-cliente"},
        {"iss": "https://google.exemplo"},
        {"exp": 1},
        {"exp": "amanhã"},
        {"sub": None},
        {"sub": ""},
        {"sub": 5},
        {"sub": "9" * 256},
    ],
)
def test_token_de_identidade_errado_e_recusado(visitante, google, mudar):
    google.mudar = mudar
    assert entrar_com_google(visitante, google).status_code == 400
    assert situacao(visitante)["configurada"] is False


@pytest.mark.parametrize(
    ("codigo", "corpo", "esperado"),
    [
        (400, '{"error": "invalid_grant"}', 400),
        (401, '{"error": "invalid_client"}', 503),
        (400, '{"error": "redirect_uri_mismatch"}', 503),
        (500, '{"error": "internal"}', 502),
        (502, "<html>", 502),
        (200, "[]", 400),
        (200, "{}", 400),
        (200, '{"id_token": "a.b"}', 400),
        (200, '{"id_token": "a.b.c"}', 400),
        (200, '{"id_token": "a.W10.c"}', 400),
    ],
)
def test_respostas_inesperadas_do_google(visitante, google, codigo, corpo, esperado):
    google.codigo_http, google.corpo = codigo, corpo
    assert entrar_com_google(visitante, google).status_code == esperado


def test_google_fora_do_ar(visitante, google, monkeypatch):
    monkeypatch.setattr(config, "google_url_do_token", "http://127.0.0.1:9/token")
    assert entrar_com_google(visitante, google).status_code == 502


@pytest.mark.parametrize("falta", ["google_client_id", "google_client_secret"])
def test_sem_a_configuracao_a_api_avisa(visitante, monkeypatch, falta):
    monkeypatch.setattr(config, falta, SecretStr("") if "secret" in falta else "")
    assert situacao(visitante)["google"] is False
    assert visitante.post("/api/google/inicio").status_code == 503
    volta = {"pedido": "x", "state": "x", "codigo": "x"}
    assert visitante.post("/api/google/entrada", json=volta).status_code == 503


def test_o_que_vem_do_google_nao_vai_para_os_registros(visitante, google, monkeypatch, caplog, capfd):
    caplog.set_level(logging.DEBUG)
    assert entrar_com_google(visitante, google).status_code == 201
    google.mudar = {"aud": "outro-cliente"}
    entrar_com_google(visitante, google)
    google.codigo_http, google.corpo = 401, '{"error": "invalid_client", "error_description": "detalhe"}'
    entrar_com_google(visitante, google)
    invalida = visitante.post("/api/google/entrada", json={"pedido": "segredo-1", "codigo": ["codigo-x"]})
    assert invalida.status_code == 422 and "segredo-1" not in invalida.text
    monkeypatch.setattr(config, "google_url_do_token", "http://127.0.0.1:9/token")
    entrar_com_google(visitante, google)
    tudo = caplog.text + "".join(capfd.readouterr())
    assert "invalid_client" in tudo and "ConnectionError" in tudo
    verificadores = [p["code_verifier"] for p in google.pedidos]
    for segredo in ("segredo-de-teste", "codigo-", "sub-1", "exemplo.invalid", "detalhe", *verificadores):
        assert segredo not in tudo


@pytest.mark.parametrize(
    "conta",
    [
        {},
        {"nome": "ana"},
        {"senha_hash": "x"},
        {"google_sub": "s", "nome": "ana"},
        {"google_sub": "s", "nome": "ana", "senha_hash": "x"},
    ],
)
def test_o_banco_so_aceita_google_ou_senha(sem_conta, conta):
    sem_conta.add(Usuario(**conta))
    with pytest.raises(IntegrityError, match="ck_usuario_google_ou_senha"):
        sem_conta.flush()


def test_o_banco_recusa_a_mesma_conta_google_duas_vezes(sem_conta):
    sem_conta.add_all(Usuario(google_sub="s") for _ in range(2))
    with pytest.raises(IntegrityError, match="uq_usuario_google_sub"):
        sem_conta.flush()


def test_a_migracao_mantem_a_senha_e_a_volta_mantem_a_conta(migrado):
    alembic = ConfigAlembic("alembic.ini")
    command.downgrade(alembic, "0015")
    try:
        with motor.begin() as c:
            c.execute(text("INSERT INTO usuario (id, nome, senha_hash) VALUES (901, 'ana', 'resumo')"))
        command.upgrade(alembic, "head")
        with motor.begin() as c:
            antes = c.execute(text("SELECT nome, senha_hash, google_sub FROM usuario")).one()
            c.execute(text("UPDATE usuario SET nome = NULL, senha_hash = NULL, google_sub = 's'"))
        command.downgrade(alembic, "0015")
        with motor.connect() as c:
            depois = c.execute(text("SELECT id, nome, senha_hash FROM usuario")).one()
    finally:
        with motor.begin() as c:
            c.execute(text("DELETE FROM usuario"))
        command.upgrade(alembic, "head")
    assert antes == ("ana", "resumo", None)
    assert depois == (901, "conta-901", "sem senha")


def test_o_limite_de_senhas_continua_valendo_antes_de_ligar(api):
    errada = {"usuario": "atleta", "senha": "senha-errada-1"}
    codigos = [api.post("/api/sessoes", json=errada).status_code for _ in range(TENTATIVAS + 1)]
    assert codigos == [401] * TENTATIVAS + [429]
