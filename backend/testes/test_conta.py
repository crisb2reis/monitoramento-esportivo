from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, insert, select, update
from sqlalchemy.exc import IntegrityError, OperationalError

from app.banco import identificar
from app.config import config
from app.conta import JANELA, TENTATIVAS, TENTATIVAS_NO_PAINEL
from app.ficticios import carregar
from app.main import app
from app.modelos import SessaoDeAcesso, TentativaDeEntrada, Usuario
from app.redefinir_senha import redefinir

SENHA = "senha-de-teste-123"
PUBLICAS = {("GET", "/api/conta"), ("POST", "/api/conta"), ("POST", "/api/sessoes"), ("GET", "/saude")}
PROTEGIDAS = [
    (metodo.upper(), caminho)
    for caminho, metodos in app.openapi()["paths"].items()
    for metodo in metodos
    if (metodo.upper(), caminho) not in PUBLICAS
]


@pytest.mark.parametrize(("metodo", "caminho"), PROTEGIDAS)
@pytest.mark.parametrize(
    "cabecalho", [{}, {"Authorization": "Bearer inventado"}, {"Authorization": "Basic YTpi"}]
)
def test_toda_rota_de_dados_exige_sessao(visitante, metodo, caminho, cabecalho):
    assert visitante.request(metodo, caminho.replace("{id}", "1"), headers=cabecalho).status_code == 401


def test_a_lista_de_rotas_protegidas_nao_esta_vazia():
    assert ("GET", "/api/hoje") in PROTEGIDAS and len(PROTEGIDAS) >= 9


def test_conta_unica(visitante, sem_conta):
    assert visitante.get("/api/conta").json() == {"configurada": False}
    assert visitante.post("/api/conta", json={"usuario": "Ana", "senha": SENHA}).status_code == 201
    assert visitante.get("/api/conta").json() == {"configurada": True}
    r = visitante.post("/api/conta", json={"usuario": "Bia", "senha": SENHA})
    assert r.status_code == 409
    assert list(sem_conta.scalars(select(Usuario.nome))) == ["ana"]


def test_o_banco_recusa_duas_contas_com_o_mesmo_usuario(sem_conta, sessao):
    identificar(sem_conta, None)
    with pytest.raises(IntegrityError, match="uq_usuario_nome"):
        sem_conta.execute(insert(Usuario).values(id=2, nome="atleta", senha_hash="x"))


def test_conta_nova_comeca_com_os_dados_ficticios(visitante, sem_conta, monkeypatch):
    monkeypatch.setattr(config, "dados_ficticios", True)
    r = visitante.post("/api/conta", json={"usuario": "Ana", "senha": SENHA})
    entrada = {"Authorization": f"Bearer {r.json()['token']}"}
    assert visitante.get("/api/situacao", headers=entrada).json()["origem"] == "ficticio"


def test_redefinir_senha_com_mais_de_uma_conta(sem_conta):
    sem_conta.add_all(Usuario(id=i, nome=n, senha_hash=n) for i, n in ((1, "ana"), (2, "bia")))
    fim = datetime.now(UTC) + JANELA
    sem_conta.flush()
    sem_conta.add_all(SessaoDeAcesso(token_hash=str(i), usuario_id=i, expira_em=fim) for i in (1, 2))
    sem_conta.commit()
    with pytest.raises(ValueError, match="mais de uma conta"):
        redefinir(sem_conta, "outra-senha-456")
    with pytest.raises(ValueError, match="Não há conta"):
        redefinir(sem_conta, "outra-senha-456", "carla")
    assert redefinir(sem_conta, "outra-senha-456", " Bia ") == "bia"
    assert list(sem_conta.scalars(select(SessaoDeAcesso.token_hash))) == ["1"]
    assert sem_conta.get(Usuario, 1).senha_hash == "ana"


def test_entrar_e_sair(api):
    r = api.post("/api/sessoes", json={"usuario": "  ATLETA ", "senha": SENHA})
    assert r.status_code == 201
    nova = {"Authorization": f"Bearer {r.json()['token']}"}
    assert api.get("/api/situacao", headers=nova).status_code == 200
    assert api.delete("/api/sessoes/atual", headers=nova).status_code == 204
    assert api.get("/api/situacao", headers=nova).status_code == 401
    # A outra sessão continua valendo.
    assert api.get("/api/situacao").status_code == 200


def test_erro_nao_revela_se_o_usuario_existe(api):
    respostas = [
        api.post("/api/sessoes", json={"usuario": u, "senha": "senha-errada-1"}) for u in ("atleta", "outra")
    ]
    assert [r.status_code for r in respostas] == [401, 401]
    assert respostas[0].json() == respostas[1].json()


def test_sessao_vence_e_e_limpa(api, sessao):
    sessao.execute(update(SessaoDeAcesso).values(expira_em=datetime.now(UTC) - timedelta(seconds=1)))
    sessao.expire_all()
    assert api.get("/api/situacao").status_code == 401
    api.post("/api/sessoes", json={"usuario": "atleta", "senha": SENHA})
    assert sessao.scalar(select(func.count()).select_from(SessaoDeAcesso)) == 1


def test_senha_e_token_nao_ficam_legiveis_no_banco(api, sessao):
    usuario = sessao.get(Usuario, 1)
    assert usuario.senha_hash.startswith("$argon2id$") and SENHA not in usuario.senha_hash
    token = api.headers["Authorization"].removeprefix("Bearer ")
    assert token not in list(sessao.scalars(select(SessaoDeAcesso.token_hash)))


@pytest.mark.parametrize("senha", ["curta", "x" * 129])
def test_senha_invalida_e_recusada_sem_ser_repetida(visitante, senha):
    r = visitante.post("/api/conta", json={"usuario": "ana", "senha": senha})
    assert r.status_code == 422
    assert senha not in r.text


def test_redefinir_senha_encerra_as_sessoes(api, sessao):
    assert redefinir(sessao, "outra-senha-456") == "atleta"
    assert api.get("/api/situacao").status_code == 401
    assert api.post("/api/sessoes", json={"usuario": "atleta", "senha": SENHA}).status_code == 401
    assert api.post("/api/sessoes", json={"usuario": "atleta", "senha": "outra-senha-456"}).status_code == 201
    with pytest.raises(ValueError, match="caracteres"):
        redefinir(sessao, "curta")


def test_muitas_senhas_erradas_bloqueiam_a_entrada(api, sessao):
    def tentar(senha):
        return api.post("/api/sessoes", json={"usuario": "atleta", "senha": senha})

    assert [tentar("senha-errada-1").status_code for _ in range(TENTATIVAS)] == [401] * TENTATIVAS
    # Nem a senha certa entra durante o bloqueio, e quem já entrou continua usando.
    bloqueada = tentar(SENHA)
    assert bloqueada.status_code == 429
    assert 0 < int(bloqueada.headers["Retry-After"]) <= JANELA.total_seconds()
    assert api.get("/api/situacao").status_code == 200

    sessao.execute(update(TentativaDeEntrada).values(em=datetime.now(UTC) - JANELA))
    assert tentar(SENHA).status_code == 201
    # Entrar zera a contagem.
    assert sessao.scalar(select(func.count()).select_from(TentativaDeEntrada)) == 0


def test_nomes_inventados_tem_limite_e_nao_sao_guardados(api, sessao):
    def tentar(nome):
        return api.post("/api/sessoes", json={"usuario": nome, "senha": "senha-errada-1"}).status_code

    # Um nome sem conta é bloqueado igual, para não revelar quais existem.
    assert [tentar("ninguem") for _ in range(TENTATIVAS + 1)] == [401] * TENTATIVAS + [429]
    guardados = sessao.scalars(select(TentativaDeEntrada.nome_hash)).all()
    assert len(guardados) == TENTATIVAS and not any("ninguem" in g for g in guardados)
    faltam = TENTATIVAS_NO_PAINEL - TENTATIVAS
    agora = datetime.now(UTC)
    sessao.add_all([TentativaDeEntrada(em=agora, nome_hash=f"{n}") for n in range(faltam)])
    sessao.commit()
    assert tentar("outro") == 429


def test_redefinir_senha_desfaz_o_bloqueio(api, sessao):
    for _ in range(TENTATIVAS + 1):
        api.post("/api/sessoes", json={"usuario": "atleta", "senha": "senha-errada-1"})
    redefinir(sessao, "outra-senha-456")
    assert api.post("/api/sessoes", json={"usuario": "atleta", "senha": "outra-senha-456"}).status_code == 201


def test_falha_nos_dados_ficticios_nao_impede_a_conta_nova(visitante, sem_conta, monkeypatch, caplog):
    def falhar(s):
        raise OperationalError("segredo", {}, Exception())

    monkeypatch.setattr(config, "dados_ficticios", True)
    monkeypatch.setattr(carregar, "carregar", falhar)
    assert visitante.post("/api/conta", json={"usuario": "eu", "senha": SENHA}).status_code == 201
    assert "Os dados de exemplo não foram gravados (OperationalError)" in caplog.text
