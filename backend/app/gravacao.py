"""Gravação de dados importados. Gravar de novo atualiza a linha, sem duplicar."""

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .modelos import Atividade, Hrv, Mes, Noite, ResumoDiario

# O que identifica cada linha. O banco garante que ela seja única.
CHAVES = {
    Atividade: ("origem", "id_origem"),
    Noite: ("data",),
    Hrv: ("data",),
    ResumoDiario: ("data",),
    Mes: ("mes",),
}


def gravar(s: Session, tabela: type, linhas: list[dict]) -> None:
    """Todas as linhas precisam ter as mesmas colunas. Uma coluna que não vier mantém o valor já gravado."""
    if not linhas:
        return
    chave = CHAVES[tabela]
    comando = insert(tabela)
    novos = {c: comando.excluded[c] for c in linhas[0] if c not in chave}
    s.execute(comando.on_conflict_do_update(index_elements=chave, set_=novos), linhas)
