"""Libera a entrada da API no banco, com um usuário que não é administrador.

python -m app.acesso    depois das migrações, com o usuário delas na DATABASE_URL
"""

import sys

import psycopg
from psycopg import sql
from sqlalchemy.exc import SQLAlchemyError

from .banco import motor
from .config import config

# Criado pela migração 0014, sem senha.
USUARIO_DA_API = "painel_api"


def liberar(senha: str) -> None:
    if not senha:
        raise ValueError("Falta a POSTGRES_PASSWORD_API")
    with motor.begin() as c:
        conexao = c.connection.driver_connection
        # Vai já resumida, para a senha não aparecer nos registros do banco.
        resumo = conexao.pgconn.encrypt_password(senha.encode(), USUARIO_DA_API.encode(), b"scram-sha-256")
        # Repete os limites: o usuário pode ter sido mudado à mão.
        comando = sql.SQL(
            "ALTER ROLE {} LOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE PASSWORD {}"
        )
        conexao.execute(comando.format(sql.Identifier(USUARIO_DA_API), sql.Literal(resumo.decode())))


def principal() -> int:
    try:
        liberar(config.postgres_password_api.get_secret_value())
    except ValueError as erro:
        print(f"{erro}.", file=sys.stderr)
        return 1
    except (SQLAlchemyError, psycopg.Error) as erro:
        print(f"Não deu certo ({type(erro).__name__}).", file=sys.stderr)
        return 1
    print("O usuário da API está pronto.")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
