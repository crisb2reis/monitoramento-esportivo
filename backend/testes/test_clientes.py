"""O painel administrativo, com a API entrando no banco com o usuário dela, sem poder de administrador."""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from garmin_falso import CHAVE
from google_falso import entrar_com_google
from pydantic import SecretStr
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app import banco, cofre, datas
from app.banco import identificar, motor
from app.config import config
from app.conta import abrir_acesso, resumir
from app.garmin import sincronizar
from app.main import app
from app.modelos import Assinatura, ConexaoGarmin, Hrv, SessaoDeAcesso, Usuario
from app.redefinir_senha import redefinir

CLIENTES = "/api/admin/clientes"


def token(resposta) -> dict[str, str]:
    assert resposta.status_code == 201, resposta.text
    return {"Authorization": f"Bearer {resposta.json()['token']}"}


@pytest.fixture
def admin(visitante, google):
    """O cliente HTTP com a sessão de quem instalou o painel."""
    visitante.headers.update(token(entrar_com_google(visitante, google, "dono")))
    return visitante


@pytest.fixture
def ana(admin, google):
    """Os cabeçalhos da sessão de uma cliente."""
    do_admin = admin.headers.pop("Authorization")
    dela = token(entrar_com_google(admin, google, "ana"))
    admin.headers["Authorization"] = do_admin
    return dela


def achar(admin, busca: str) -> dict:
    return admin.get(CLIENTES, params={"busca": busca}).json()["clientes"][0]


def mudar(admin, id: int, **plano):
    return admin.put(f"{CLIENTES}/{id}/assinatura", json=plano)


def test_o_primeiro_e_o_administrador_e_os_outros_comecam_o_teste(admin, ana):
    r = admin.get(CLIENTES).json()
    assert (r["total"], r["pagina"], r["paginas"]) == (2, 1, 1)
    assert r["por_estado"] == {"teste": 1, "sem_plano": 1}
    cliente, dono = r["clientes"]
    assert (dono["email"], dono["admin"], dono["plano"]) == ("dono@exemplo.invalid", True, None)
    hoje = datas.hoje()
    assert cliente == {
        "id": cliente["id"],
        "email": "ana@exemplo.invalid",
        "admin": False,
        "estado": "teste",
        "plano": "teste",
        "modalidade": None,
        "situacao": "ativa",
        "valida_ate": f"{hoje + timedelta(days=7)}",
        "criado_em": f"{hoje}",
        "ultima_entrada_em": f"{hoje}",
        "suspensa_em": None,
    }
    assert admin.get("/api/eu").json() == {"admin": True, "com_senha": False, "sexo": None}
    assert admin.get("/api/eu", headers=ana).json() == {"admin": False, "com_senha": False, "sexo": None}


def test_plano_vencido_fecha_as_telas_do_cliente_e_nunca_as_do_administrador(admin, ana):
    ontem = f"{datas.hoje() - timedelta(days=1)}"
    assert admin.get("/api/situacao", headers=ana).status_code == 200
    for conta in admin.get(CLIENTES).json()["clientes"]:
        assert mudar(admin, conta["id"], plano="dois_esportes", valida_ate=ontem).status_code == 200
    assert admin.get("/api/situacao", headers=ana).status_code == 402
    assert admin.get("/api/situacao").status_code == 200
    amanha = f"{datas.hoje() + timedelta(days=1)}"
    mudar(admin, achar(admin, "ana")["id"], plano="dois_esportes", valida_ate=amanha)
    assert admin.get("/api/situacao", headers=ana).status_code == 200


def test_so_o_administrador_entra_nas_rotas(admin, ana):
    id = achar(admin, "ana")["id"]
    rotas = [
        ("GET", CLIENTES, None),
        ("GET", f"{CLIENTES}/{id}", None),
        ("PUT", f"{CLIENTES}/{id}/assinatura", {"plano": "dois_esportes"}),
        ("POST", f"{CLIENTES}/{id}/suspensao", {}),
        ("DELETE", f"{CLIENTES}/{id}/suspensao", None),
    ]
    # Uma rota nova precisa entrar nesta lista.
    conhecidas = {(m, c.replace(str(id), "{id}")) for m, c, _ in rotas}
    caminhos = admin.app.openapi()["paths"]
    assert conhecidas == {
        (m.upper(), c) for c, metodos in caminhos.items() if c.startswith("/api/admin") for m in metodos
    }
    for metodo, caminho, corpo in rotas:
        assert admin.request(metodo, caminho, json=corpo, headers=ana).status_code == 403
        inventado = {"Authorization": "Bearer inventado"}
        assert admin.request(metodo, caminho, json=corpo, headers=inventado).status_code == 401
    assert achar(admin, "ana")["plano"] == "teste"


def test_mudar_o_plano_e_guardar_o_historico(admin, ana):
    id = achar(admin, "ana")["id"]
    ate = datas.hoje() + timedelta(days=30)
    r = mudar(admin, id, plano="um_esporte", modalidade="corrida", valida_ate=f"{ate}")
    assert r.status_code == 200
    c = r.json()["cliente"]
    assert (c["estado"], c["plano"], c["modalidade"], c["valida_ate"]) == (
        "ativo",
        "um_esporte",
        "corrida",
        f"{ate}",
    )
    [acao] = r.json()["acoes"]
    assert (acao["acao"], acao["por"]) == ("plano", "dono@exemplo.invalid")
    assert acao["detalhe"].endswith(f"Para: Um esporte (corrida), ativa, até {ate:%d/%m/%Y}")
    # Salvar sem mudar nada não enche o histórico.
    igual = mudar(admin, id, plano="um_esporte", modalidade="corrida", valida_ate=f"{ate}")
    assert len(igual.json()["acoes"]) == 1
    # O esporte sai junto com o plano que o usa.
    outro = mudar(admin, id, plano="dois_esportes_anual", modalidade="corrida").json()
    assert (outro["cliente"]["modalidade"], outro["cliente"]["valida_ate"]) == (None, None)
    sem = mudar(admin, id, plano=None).json()
    assert (sem["cliente"]["estado"], sem["cliente"]["plano"]) == ("sem_plano", None)
    assert [a["detalhe"][-9:] for a in sem["acoes"]][0] == "sem plano"
    assert admin.get(f"{CLIENTES}/{id}").json() == sem


@pytest.mark.parametrize(
    ("situacao", "dias", "estado"),
    [
        ("ativa", 0, "ativo"),
        ("ativa", -1, "vencido"),
        ("pendente", 1, "pendente"),
        ("pendente", -1, "vencido"),
        ("cancelada", 5, "cancelado"),
    ],
)
def test_o_estado_sai_da_situacao_e_do_prazo(admin, ana, situacao, dias, estado):
    id = achar(admin, "ana")["id"]
    ate = f"{datas.hoje() + timedelta(days=dias)}"
    r = mudar(admin, id, plano="dois_esportes", situacao=situacao, valida_ate=ate)
    assert r.json()["cliente"]["estado"] == estado
    filtrada = admin.get(CLIENTES, params={"estado": estado}).json()
    assert [c["id"] for c in filtrada["clientes"]] == [id]
    assert filtrada["por_estado"][estado] == 1


@pytest.mark.parametrize(
    "corpo",
    [
        {},
        {"plano": "ouro"},
        {"plano": "um_esporte"},
        {"plano": "um_esporte", "modalidade": "natacao"},
        {"plano": "teste", "situacao": "suspensa"},
        {"plano": "teste", "valida_ate": "amanhã"},
        {"plano": "teste", "valida_ate": "0027-01-01"},
    ],
)
def test_plano_invalido_e_recusado(admin, ana, corpo):
    id = achar(admin, "ana")["id"]
    antes = admin.get(f"{CLIENTES}/{id}").json()
    assert mudar(admin, id, **corpo).status_code == 422
    assert admin.get(f"{CLIENTES}/{id}").json() == antes


def test_suspender_encerra_as_sessoes_e_reativar_devolve_o_acesso(admin, ana, google, sem_conta):
    id = achar(admin, "ana")["id"]
    caminho = f"{CLIENTES}/{id}/suspensao"
    assert admin.get("/api/metas", headers=ana).status_code == 200
    r = admin.post(caminho, json={"motivo": "  Pediu uma pausa "}).json()
    assert r["cliente"]["estado"] == "suspenso"
    assert (r["acoes"][0]["acao"], r["acoes"][0]["detalhe"]) == ("suspensao", "Pediu uma pausa")
    # De novo, em outra janela: nada muda.
    assert len(admin.post(caminho, json={}).json()["acoes"]) == 1
    assert admin.get("/api/metas", headers=ana).status_code == 401
    do_admin = admin.headers.pop("Authorization")
    assert entrar_com_google(admin, google, "ana").status_code == 423
    identificar(sem_conta, None)
    assert not sem_conta.scalars(select(SessaoDeAcesso).where(SessaoDeAcesso.usuario_id == id)).all()
    # Uma sessão que escapasse da limpeza também não valeria.
    sem_conta.add(
        SessaoDeAcesso(
            token_hash=resumir("escapou"),
            usuario_id=id,
            expira_em=datetime.now(UTC) + timedelta(days=1),
        )
    )
    sem_conta.commit()
    escapou = {"Authorization": "Bearer escapou"}
    assert admin.get("/api/metas", headers=escapou).status_code == 401

    admin.headers["Authorization"] = do_admin
    r = admin.delete(caminho).json()
    assert (r["cliente"]["estado"], r["cliente"]["suspensa_em"]) == ("teste", None)
    assert [a["acao"] for a in r["acoes"]] == ["reativacao", "suspensao"]
    assert len(admin.delete(caminho).json()["acoes"]) == 2
    admin.headers.pop("Authorization")
    assert entrar_com_google(admin, google, "ana").status_code == 201


def test_o_administrador_nao_se_tranca_do_lado_de_fora(admin, ana):
    dono = achar(admin, "dono")["id"]
    assert admin.post(f"{CLIENTES}/{dono}/suspensao", json={}).status_code == 409
    apagar = {"confirmacao": "APAGAR TUDO"}
    r = admin.request("DELETE", "/api/dados", json=apagar)
    assert (r.status_code, "ainda tem clientes" in r.json()["detail"]) == (409, True)
    assert admin.request("DELETE", "/api/dados", json=apagar, headers=ana).status_code == 204
    # Sem clientes, ele pode sair.
    assert admin.get(CLIENTES).json()["total"] == 1
    assert admin.request("DELETE", "/api/dados", json=apagar).status_code == 204


def test_cliente_que_nao_existe(admin):
    for metodo, resto, corpo in (
        ("GET", "", None),
        ("PUT", "/assinatura", {"plano": None}),
        ("POST", "/suspensao", {}),
        ("DELETE", "/suspensao", None),
    ):
        assert admin.request(metodo, f"{CLIENTES}/999999{resto}", json=corpo).status_code == 404


def test_busca_filtros_e_paginas(admin, sem_conta):
    identificar(sem_conta, None)
    novos = [Usuario(google_sub=f"s{i}", email=f"pessoa_{i:02}@exemplo.invalid") for i in range(30)]
    sem_conta.add_all([*novos, Usuario(google_sub="x", email="pessoaX1@exemplo.invalid")])
    sem_conta.flush()
    sem_conta.add(Assinatura(usuario_id=novos[0].id, plano="um_esporte", modalidade="pedal"))
    sem_conta.commit()

    def pedir(**p):
        r = admin.get(CLIENTES, params=p)
        assert r.status_code == 200
        return r.json()

    primeira, segunda = pedir(), pedir(pagina=2)
    assert (primeira["total"], primeira["paginas"]) == (32, 2)
    assert [len(p["clientes"]) for p in (primeira, segunda)] == [25, 7]
    assert not {c["id"] for c in primeira["clientes"]} & {c["id"] for c in segunda["clientes"]}
    # Uma página além do fim mostra a última.
    assert pedir(pagina=99) == segunda
    # O sublinhado e a porcentagem são letras comuns, e maiúsculas não importam.
    assert pedir(busca="PESSOA_")["total"] == 30
    assert pedir(busca="%")["total"] == 0
    assert [c["id"] for c in pedir(busca=str(novos[3].id))["clientes"]][-1] == novos[3].id
    um = pedir(plano="um_esporte", estado="ativo")
    assert [c["email"] for c in um["clientes"]] == ["pessoa_00@exemplo.invalid"]
    assert um["por_estado"] == primeira["por_estado"]
    for p in ({"estado": "x"}, {"plano": "x"}, {"pagina": 0}, {"busca": "\0"}):
        assert admin.get(CLIENTES, params=p).status_code == 422


def test_o_email_acompanha_a_conta_google_e_so_vale_confirmado(admin, google):
    google.mudar = {"email": "novo@exemplo.invalid"}
    entrar_com_google(admin, google, "dono")
    assert achar(admin, "novo")["admin"] is True
    for ruim in ({"email_verified": False, "email": "falso@x.invalid"}, {"email": 5}, {"email": None}):
        google.mudar = ruim
        assert entrar_com_google(admin, google, "dono").status_code == 201
    assert achar(admin, "")["email"] == "novo@exemplo.invalid"


def test_no_banco_uma_conta_nao_muda_o_proprio_plano_nem_vira_administradora(admin, ana, sem_conta):
    id = achar(admin, "ana")["id"]
    identificar(sem_conta, id)
    assert sem_conta.scalars(text("SELECT usuario_id FROM assinaturas")).all() == [id]
    for comando in (
        "UPDATE usuario SET admin = true",
        "UPDATE usuario SET suspensa_em = NULL",
        "UPDATE assinaturas SET valida_ate = NULL",
        "DELETE FROM assinaturas",
        "SELECT * FROM acoes_da_administracao",
    ):
        with pytest.raises(DBAPIError, match="InsufficientPrivilege"), sem_conta.begin_nested():
            sem_conta.execute(text(comando))
    identificar(sem_conta, None)
    with pytest.raises(DBAPIError, match="InsufficientPrivilege"), sem_conta.begin_nested():
        sem_conta.execute(text("UPDATE usuario SET admin = true"))


@pytest.mark.parametrize(
    ("plano", "regra"),
    [
        ({"plano": "ouro"}, "plano"),
        ({"plano": "um_esporte"}, "um_esporte"),
        ({"plano": "teste", "modalidade": "pedal"}, "um_esporte"),
        ({"plano": "teste", "situacao": "vencida"}, "situacao"),
    ],
)
def test_o_banco_recusa_uma_assinatura_incoerente(sessao, plano, regra):
    identificar(sessao, None)
    sessao.add(Assinatura(usuario_id=1, **plano))
    with pytest.raises(IntegrityError, match=f"ck_assinaturas_{regra}"):
        sessao.flush()


def test_a_migracao_faz_da_conta_antiga_a_administradora(migrado):
    alembic = Config("alembic.ini")
    command.downgrade(alembic, "0016")
    try:
        with motor.begin() as c:
            c.execute(text("INSERT INTO usuario (id, google_sub) VALUES (901, 'a'), (902, 'b')"))
        command.upgrade(alembic, "head")
        with motor.connect() as c:
            depois = c.execute(text("SELECT id, admin FROM usuario ORDER BY id")).all()
    finally:
        with motor.begin() as c:
            c.execute(text("DELETE FROM usuario"))
        command.upgrade(alembic, "head")
    assert [tuple(x) for x in depois] == [(901, True), (902, False)]


def test_a_sincronizacao_pula_as_contas_suspensas(migrado):
    with Session(motor) as s:
        s.add_all([Usuario(id=901, google_sub="a"), Usuario(id=902, google_sub="b", suspensa_em=func.now())])
        s.commit()
    try:
        assert sincronizar.contas() == [901]
    finally:
        with motor.begin() as c:
            c.execute(text("DELETE FROM usuario WHERE id IN (901, 902)"))


@pytest.mark.parametrize("quando", ["antes", "no meio"])
def test_suspender_para_a_sincronizacao_que_ja_comecou(sessao, falso, cofre_aberto, monkeypatch, quando):
    def suspender():
        identificar(sessao, None)
        sessao.execute(text("UPDATE usuario SET suspensa_em = now()"))
        sessao.commit()
        identificar(sessao, 1)

    def suspender_no_meio(s, g, de, ate):
        suspender()
        return sincronizar.hrv(s, g, de, ate)

    sessao.add(ConexaoGarmin(chave_cifrada=cofre.cifrar(CHAVE), vence_em=datas.hoje()))
    sessao.commit()
    if quando == "antes":
        suspender()
        assert sincronizar.verificar(sessao, agora=True) is None
    else:
        monkeypatch.setattr(sincronizar, "TIPOS", {"hrv": ("HRV", suspender_no_meio)})
        assert sincronizar.verificar(sessao, agora=True) in ("falha", "parcial")
    assert not sessao.scalars(select(Hrv)).all()


def test_o_cadastro_em_andamento_termina_antes_de_o_administrador_sair(migrado, motor_da_api, monkeypatch):
    """Sem esperar, sobraria um cliente em um painel sem administrador."""
    monkeypatch.setattr(banco, "motor", motor_da_api)
    with Session(motor) as s:
        s.add(Usuario(id=901, google_sub="dono", admin=True))
        s.commit()
        sessao = abrir_acesso(s, 901)
    cabecalho = {"Authorization": f"Bearer {sessao.token}"}
    pedido = {"json": {"confirmacao": "APAGAR TUDO"}, "headers": cabecalho}
    try:
        with ThreadPoolExecutor(1) as fora, motor.connect() as c:
            c.execute(text("SELECT pg_advisory_xact_lock(hashtext('criar_conta'))"))
            c.execute(text("INSERT INTO usuario (id, google_sub) VALUES (902, 'novo')"))
            resposta = fora.submit(TestClient(app).request, "DELETE", "/api/dados", **pedido)
            time.sleep(0.5)
            assert not resposta.done()
            c.commit()
            assert resposta.result(10).status_code == 409
    finally:
        with motor.begin() as c:
            c.execute(text("DELETE FROM usuario"))


def test_a_volta_da_migracao_recusa_contas_suspensas(migrado):
    with motor.begin() as c:
        c.execute(text("INSERT INTO usuario (id, google_sub, suspensa_em) VALUES (901, 'a', now())"))
    try:
        with pytest.raises(DBAPIError):
            command.downgrade(Config("alembic.ini"), "0016")
    finally:
        with motor.begin() as c:
            c.execute(text("DELETE FROM usuario"))


def test_recuperar_a_conta_do_administrador_com_clientes(admin, ana, google, sem_conta):
    identificar(sem_conta, None)
    with pytest.raises(
        ValueError, match=r"conta-\d+ \(dono@exemplo.invalid, administrador\), conta-\d+ \(ana@"
    ):
        redefinir(sem_conta, "outra-senha-456")
    nome = redefinir(sem_conta, "outra-senha-456", f"conta-{achar_id(sem_conta, 'dono')}")
    identificar(sem_conta, None)
    admin.headers.pop("Authorization")
    # Clicou no Google antes da senha: nasceu uma conta de cliente.
    engano = token(entrar_com_google(admin, google, "novo"))
    entrada = {"usuario": nome, "senha": "outra-senha-456"}
    com_senha = token(admin.post("/api/sessoes", json=entrada))
    admin.headers.update(com_senha)
    r = entrar_com_google(admin, google, "novo")
    assert (r.status_code, "já é de outra conta" in r.json()["detail"]) == (409, True)
    # A conta nova sai, e a ligação dá certo.
    apagar = {"confirmacao": "APAGAR TUDO"}
    assert admin.request("DELETE", "/api/dados", json=apagar, headers=engano).status_code == 204
    admin.headers.update(token(entrar_com_google(admin, google, "novo")))
    assert admin.get("/api/eu").json() == {"admin": True, "com_senha": False, "sexo": None}


def achar_id(s, sub: str) -> int:
    return s.scalars(select(Usuario.id).where(Usuario.google_sub == sub)).one()


@pytest.mark.parametrize("atual", ["", "cortada"])
def test_sem_chave_de_cifragem_so_o_administrador_ve_o_comando(admin, ana, monkeypatch, atual):
    monkeypatch.setattr(config, "chave_de_cifragem", SecretStr(atual))
    nova = {"chave": "chave-de-teste", "vence_em": str(datas.hoje() + timedelta(days=90))}
    do_admin = admin.post("/api/garmin", json=nova)
    dela = admin.post("/api/garmin", json=nova, headers=ana)
    assert do_admin.status_code == dela.status_code == 503
    for parte in ("coloque a mesma de volta", ".env", "python -m app.cofre", "docker compose up -d"):
        assert parte in do_admin.json()["detail"]
    assert "Fale com ele" in dela.json()["detail"]
    assert "docker" not in dela.json()["detail"]
