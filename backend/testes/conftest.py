"""Testes em um PostgreSQL de verdade. O banco indicado é apagado a cada execução."""

import base64
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

URL = os.environ.get(
    "DATABASE_URL_TESTE", "postgresql+psycopg://painel:painel-local@localhost:5434/painel_teste"
)
os.environ["DATABASE_URL"] = URL
os.environ["CHAVE_DE_CIFRAGEM"] = ""
os.environ["DADOS_FICTICIOS"] = "false"
# Inventadas. Sem elas, o .env de quem roda os testes seria usado.
os.environ["GOOGLE_CLIENT_ID"] = "cliente-de-teste"
os.environ["GOOGLE_CLIENT_SECRET"] = "segredo-de-teste"
os.environ["GOOGLE_URL_DO_TOKEN"] = "http://127.0.0.1:9"
# Desligada: só os testes da cobrança a ligam, com um Mercado Pago de mentira.
os.environ["MERCADO_PAGO_ACCESS_TOKEN"] = ""
os.environ["MERCADO_PAGO_ASSINATURA_SECRETA"] = ""
os.environ["MERCADO_PAGO_URL"] = "http://127.0.0.1:9"
os.environ["ENDERECO_DO_PAINEL"] = "http://localhost:3003"
os.environ["FUSO_HORARIO"] = "America/Sao_Paulo"
# Endereço sem servidor: um teste que esqueça de simular o Garmin falha em vez de chamar a API real.
os.environ["GARMIN_PERSONAL_API_BASE_URL"] = "http://127.0.0.1:9"

from alembic import command  # noqa: E402
from alembic.config import Config as ConfigAlembic  # noqa: E402
from cryptography.fernet import Fernet  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from garmin_falso import falso  # noqa: E402, F401
from google_falso import google  # noqa: E402, F401
from mercado_pago_falso import mercado  # noqa: E402, F401
from pydantic import SecretStr  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import acesso, banco  # noqa: E402
from app.banco import abrir_instante, abrir_sessao, identificar, motor  # noqa: E402
from app.config import config  # noqa: E402
from app.conta import cifra  # noqa: E402
from app.ficticios import carregar as exemplos  # noqa: E402
from app.ficticios import medidas  # noqa: E402
from app.ficticios.carregar import carregar  # noqa: E402
from app.main import app  # noqa: E402
from app.modelos import Usuario  # noqa: E402

SENHA = "senha-de-teste-123"
# A mesma regra do docker-compose.yml. O usuário da API vale para o servidor inteiro: com outra senha,
# os testes tirariam o acesso de um painel que use o mesmo servidor.
SENHA_DO_BANCO = config.postgres_password_api.get_secret_value() or motor.url.password
SENHA_CIFRADA = cifra.hash(SENHA)


def fazer_uma_vez(modulo, nome: str) -> None:
    """Guarda o resultado de cada treino de exemplo, que é sempre o mesmo. Repetir as contas em cada teste
    levava a maior parte do tempo de carregar os dados."""
    original, feitos = getattr(modulo, nome), {}

    def guardada(treino, *resto):
        chave = treino if isinstance(treino, str) else treino["id"]
        if chave not in feitos:
            feitos[chave] = original(treino, *resto)
        return feitos[chave]

    setattr(modulo, nome, guardada)


for modulo, nome in ((exemplos, "percurso"), (medidas, "colunas"), (medidas, "voltas")):
    fazer_uma_vez(modulo, nome)

assert motor.url.database and motor.url.database.endswith("_teste"), "Use um banco terminado em _teste"


@pytest.fixture(scope="session")
def migrado():
    alembic = ConfigAlembic("alembic.ini")
    command.downgrade(alembic, "base")
    command.upgrade(alembic, "head")
    acesso.liberar(SENHA_DO_BANCO)


@pytest.fixture(scope="session")
def motor_da_api(migrado):
    """Entra no banco como a API de verdade, e não como administrador."""
    da_api = create_engine(
        motor.url.set(username=acesso.USUARIO_DA_API, password=SENHA_DO_BANCO), hide_parameters=True
    )
    event.listen(da_api, "handle_error", banco.tirar_valores_do_erro)
    yield da_api
    da_api.dispose()


@pytest.fixture
def sem_conta(motor_da_api):
    """Um painel sem nenhuma conta. Tudo o que o teste grava é desfeito no final."""
    with motor_da_api.connect() as conexao:
        transacao = conexao.begin()
        with Session(conexao, join_transaction_mode="create_savepoint") as s:
            yield s
        transacao.rollback()


@pytest.fixture
def sessao(sem_conta):
    """Com a conta 1 criada e identificada."""
    sem_conta.add(Usuario(id=1, nome="atleta", senha_hash=SENHA_CIFRADA))
    sem_conta.commit()
    identificar(sem_conta, 1)
    return sem_conta


@pytest.fixture
def visitante(sem_conta):
    """Cliente sem sessão."""

    def emprestar():
        """Cada pedido começa sem conta, como em uma sessão nova do banco."""
        conta = sem_conta.info.get("usuario_id")
        identificar(sem_conta, None)
        try:
            yield sem_conta
        except HTTPException:
            # Um pedido recusado também devolve a conta do teste.
            identificar(sem_conta, conta)
            raise
        identificar(sem_conta, conta)

    app.dependency_overrides[abrir_sessao] = emprestar
    app.dependency_overrides[abrir_instante] = lambda: sem_conta
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def api(sessao, visitante):
    """Cliente com a conta criada e a sessão aberta."""
    r = visitante.post("/api/sessoes", json={"usuario": "Atleta", "senha": SENHA})
    visitante.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return visitante


@pytest.fixture
def com_dados(sessao):
    carregar(sessao)
    return sessao


@pytest.fixture
def cofre_aberto(monkeypatch):
    chave = Fernet.generate_key().decode()
    monkeypatch.setattr(config, "chave_de_cifragem", SecretStr(chave))
    return chave


@pytest.fixture
def servidor(monkeypatch):
    """Garmin de mentira, neste computador, que confere a troca da chave pelo token."""
    corpo = base64.urlsafe_b64encode(json.dumps({"exp": 4102444800}).encode()).decode().rstrip("=")
    token = f"a.{corpo}.b"
    pedidos = []

    class Garmin(BaseHTTPRequestHandler):
        def responder(self, esperado: str, resposta: str) -> None:
            pedidos.append((self.command, self.path))
            certo = self.headers["Authorization"] == esperado
            self.send_response(200 if certo else 401)
            self.end_headers()
            self.wfile.write((resposta if certo else "dado-pessoal").encode())

        def do_POST(self):
            self.responder("ApiKey chave-de-teste", token)

        def do_GET(self):
            self.responder(f"Bearer {token}", "{}")

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Garmin)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    monkeypatch.setenv("GARMIN_PERSONAL_API_BASE_URL", f"http://127.0.0.1:{http.server_port}")
    yield pedidos
    http.shutdown()
    http.server_close()
