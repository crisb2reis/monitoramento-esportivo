"""Testes em um PostgreSQL de verdade. O banco indicado é apagado a cada execução."""

import os

import pytest

URL = os.environ.get(
    "DATABASE_URL_TESTE", "postgresql+psycopg://painel:painel-local@localhost:5434/painel_teste"
)
os.environ["DATABASE_URL"] = URL
os.environ["GARMIN_PERSONAL_API_KEY"] = ""
os.environ["FUSO_HORARIO"] = "America/Sao_Paulo"
# Endereço sem servidor: um teste que esqueça de simular o Garmin falha em vez de chamar a API real.
os.environ["GARMIN_PERSONAL_API_BASE_URL"] = "http://127.0.0.1:9"

from alembic import command  # noqa: E402
from alembic.config import Config as ConfigAlembic  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.banco import abrir_sessao, motor  # noqa: E402
from app.ficticios.carregar import carregar  # noqa: E402
from app.main import app  # noqa: E402

SENHA = "senha-de-teste-123"

assert motor.url.database and motor.url.database.endswith("_teste"), "Use um banco terminado em _teste"


@pytest.fixture(scope="session")
def migrado():
    alembic = ConfigAlembic("alembic.ini")
    command.downgrade(alembic, "base")
    command.upgrade(alembic, "head")


@pytest.fixture
def sessao(migrado):
    """Tudo o que o teste grava é desfeito no final."""
    with motor.connect() as conexao:
        transacao = conexao.begin()
        with Session(conexao, join_transaction_mode="create_savepoint") as s:
            yield s
        transacao.rollback()


@pytest.fixture
def visitante(sessao):
    """Cliente sem sessão."""
    app.dependency_overrides[abrir_sessao] = lambda: sessao
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def api(visitante):
    """Cliente com a conta criada e a sessão aberta."""
    r = visitante.post("/api/conta", json={"usuario": "Atleta", "senha": SENHA})
    visitante.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return visitante


@pytest.fixture
def com_dados(sessao):
    carregar(sessao)
    return sessao
