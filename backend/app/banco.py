from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Connection, create_engine, event, false, text
from sqlalchemy.engine import ExceptionContext
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

from .config import config
from .modelos import PAPEL, Atividade, Meta, PorConta, Prova, TreinoPlanejado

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


# Separação das contas. São duas barreiras, para um descuido em uma não mostrar dados de outra pessoa:
# 1. toda consulta do SQLAlchemy às tabelas PorConta recebe sozinha o filtro da conta;
# 2. o PostgreSQL só mostra ao PAPEL as linhas da conta (RLS). Vale também para SQL escrito à mão.
# A API entra no banco com um usuário que, sem o PAPEL, só alcança as tabelas da entrada (app/acesso.py).


def identificar(s: Session, usuario_id: int | None) -> None:
    """Daqui em diante, a sessão do banco só vê e só grava o que é desta conta."""
    s.info["usuario_id"] = usuario_id
    # O plano é de cada conta. Quem limita é plano.limitar_ao_plano.
    s.info["esporte"] = None
    if s.in_transaction():
        _avisar_o_banco(s.connection(), usuario_id)


def conta_atual(s: Session) -> int:
    usuario_id = s.info.get("usuario_id")
    if usuario_id is None:
        raise RuntimeError("Falta identificar a conta")
    return usuario_id


def _avisar_o_banco(c: Connection, usuario_id: int | None) -> None:
    # O terceiro valor limita os dois à transação: a conexão volta limpa para o próximo pedido.
    comando = text("SELECT set_config('app.usuario_id', :conta, true), set_config('role', :papel, true)")
    conhecida = usuario_id is not None
    c.execute(
        comando, {"conta": str(usuario_id) if conhecida else "", "papel": PAPEL if conhecida else "none"}
    )


@event.listens_for(Session, "after_begin")
def _comecar_transacao(s: Session, _, c: Connection) -> None:
    _avisar_o_banco(c, s.info.get("usuario_id"))


@event.listens_for(Session, "do_orm_execute")
def _filtrar_pela_conta(e: ORMExecuteState) -> None:
    """Sem conta identificada, nenhuma linha das tabelas PorConta aparece por aqui."""
    if not (e.is_select or e.is_update or e.is_delete):
        return
    # Nenhuma conta tem o número 0. Um None aqui viraria outro comando, "IS NULL".
    conta = e.session.info.get("usuario_id") or 0
    filtro = with_loader_criteria(PorConta, lambda t: t.usuario_id == conta, include_aliases=True)
    e.statement = e.statement.options(filtro, *_so_o_esporte(e.session.info.get("esporte")))


def _so_o_esporte(esporte: str | None) -> list:
    """As linhas do outro esporte somem das consultas. Marcas e voltas seguem a atividade delas."""
    if esporte is None:
        return []
    outro = "pedal" if esporte == "corrida" else "corrida"
    criterios = {
        Atividade: Atividade.modalidade == esporte,
        TreinoPlanejado: TreinoPlanejado.modalidade == esporte,
        Meta: Meta.medida != f"distancia_{outro}",
    }
    if esporte == "pedal":
        criterios[Prova] = false()  # As provas e a estimativa delas são de corrida.
    return [with_loader_criteria(t, c, include_aliases=True) for t, c in criterios.items()]


def abrir_sessao() -> Iterator[Session]:
    with Session(motor) as sessao:
        yield sessao


Sessao = Annotated[Session, Depends(abrir_sessao)]


def abrir_instante() -> Iterator[Session]:
    """Todas as consultas veem o banco como estava na primeira, mesmo com uma sincronização no meio."""
    with Session(motor.execution_options(isolation_level="REPEATABLE READ")) as sessao:
        yield sessao


Instante = Annotated[Session, Depends(abrir_instante)]
