from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine, event
from sqlalchemy.engine import ExceptionContext
from sqlalchemy.orm import Session

from .config import config

# Sem hide_parameters, um erro de SQL escreveria os valores gravados no log.
motor = create_engine(
    config.database_url, pool_pre_ping=True, hide_parameters=True, connect_args={"connect_timeout": 10}
)


@event.listens_for(motor, "handle_error")
def tirar_valores_do_erro(contexto: ExceptionContext) -> None:
    """O PostgreSQL repete a linha recusada no texto do erro. Fica só o que ajuda a achar a causa."""
    original = contexto.original_exception
    codigo = getattr(original, "sqlstate", None)
    if codigo is None:  # Não veio de um comando recusado pelo banco. Exemplo: falha de conexão.
        return
    d = original.diag
    onde = [n for n in (d.table_name, d.column_name, d.constraint_name) if n]
    resumo = " ".join([type(original).__name__, f"(SQLSTATE {codigo})", *onde])
    original.args = (resumo,)
    if contexto.sqlalchemy_exception is not None:
        contexto.sqlalchemy_exception.args = (resumo,)


def abrir_sessao() -> Iterator[Session]:
    with Session(motor) as sessao:
        yield sessao


Sessao = Annotated[Session, Depends(abrir_sessao)]


def abrir_instante() -> Iterator[Session]:
    """Todas as consultas veem o banco como estava na primeira, mesmo com uma sincronização no meio."""
    with Session(motor.execution_options(isolation_level="REPEATABLE READ")) as sessao:
        yield sessao


Instante = Annotated[Session, Depends(abrir_instante)]
